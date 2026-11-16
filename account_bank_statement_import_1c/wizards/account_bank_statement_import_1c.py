# -*- encoding: utf-8 -*-
# Copyright ArtLineStudio Ltd, 2019 (<https://artline-erp.ru>)
# Author: George Yanguzov <info@artline-erp.ru>
# License AGPL-3.0 or later (<http://www.gnu.org/licenses/agpl>).

import logging
import re
import dateutil.parser

from odoo import api, models
from odoo.exceptions import UserError
from odoo.addons.base.models.res_bank import sanitize_account_number

_logger = logging.getLogger(__name__)

try:
    import chardet
except ImportError:
    chardet = None


class AccountStatementImport(models.TransientModel):
    _inherit = "account.statement.import"

    @api.model
    def _check_1c(self, data_file):
        """Check if data file starts with 1CClientBankExchange header."""
        if not data_file:
            return False
        data = data_file.lstrip()
        return data.startswith(b"1CClientBankExchange") or data.startswith(b"\xef\xbb\xbf1CClientBankExchange")

    def _detect_and_decode_1c(self, data_file):
        """Detect encoding and decode 1C Client-Bank file data without mojibake."""
        # 1. UTF-8 with BOM
        if data_file.startswith(b"\xef\xbb\xbf"):
            try:
                return data_file[3:].decode("utf-8")
            except UnicodeDecodeError:
                pass

        # 2. Try UTF-8 first: if it decodes cleanly and contains cyrillic characters,
        # it is UTF-8 regardless of what the header says (e.g. text editors re-saved in UTF-8).
        try:
            text_utf8 = data_file.decode("utf-8")
            if any("\u0400" <= ch <= "\u04ff" for ch in text_utf8):
                return text_utf8
        except UnicodeDecodeError:
            pass

        # 3. Check header for encoding hint
        header_sample = data_file[:500].decode("ascii", errors="ignore")
        match = re.search(r"Кодировка=(Windows|DOS|UTF-?8)", header_sample, re.IGNORECASE)
        hint = match.group(1).lower() if match else None

        if hint in ("windows", "win"):
            encodings = ["cp1251", "utf-8", "cp866"]
        elif hint in ("dos", "ibm866"):
            encodings = ["cp866", "cp1251", "utf-8"]
        else:
            encodings = ["cp1251", "utf-8", "cp866"]

        for enc in encodings:
            try:
                return data_file.decode(enc)
            except UnicodeDecodeError:
                continue

        # 4. Fallback to chardet
        if chardet:
            try:
                detected = chardet.detect(data_file[:4096])
                if detected and detected.get("encoding"):
                    return data_file.decode(detected["encoding"])
            except Exception as e:
                _logger.debug("chardet failed: %s", e)

        # 5. Ultimate fallback
        return data_file.decode("cp1251", errors="replace")

    def _parse_file(self, data_file):
        if not self._check_1c(data_file):
            return super()._parse_file(data_file)

        try:
            file_text = self._detect_and_decode_1c(data_file)
        except Exception as e:
            raise UserError(self.env._("Could not decode the 1C bank statement file: %s", str(e))) from e

        lines = file_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

        header = {}
        account_sections = []
        doc_sections = []
        current_section = None
        current_dict = {}

        for line in lines:
            line = line.strip()
            if not line:
                continue
            if line == "1CClientBankExchange":
                current_section = "HEADER"
                continue
            if line == "СекцияРасчСчет":
                current_section = "ACCOUNT"
                current_dict = {}
                continue
            if line == "КонецРасчСчет":
                if current_section == "ACCOUNT":
                    account_sections.append(current_dict)
                    current_dict = {}
                    current_section = None
                continue
            if line.startswith("СекцияДокумент="):
                doc_type = line.split("=", 1)[1].strip()
                current_section = "DOC"
                current_dict = {"__doc_type__": doc_type}
                continue
            if line == "КонецДокумента":
                if current_section == "DOC":
                    doc_sections.append(current_dict)
                    current_dict = {}
                    current_section = None
                continue

            if "=" in line:
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip()
                if current_section == "HEADER":
                    header[k] = v
                elif current_section in ("ACCOUNT", "DOC"):
                    current_dict[k] = v

        # Bank account number
        account_number = header.get("РасчСчет")
        if not account_number and account_sections:
            account_number = account_sections[0].get("РасчСчет")
        account_number = sanitize_account_number(account_number)

        # Balances:
        # VTB has 1 account section; Sber splits by days (e.g. 16 sections).
        # We take starting balance from the first day and ending balance from the last day.
        bal_start = float(account_sections[0].get("НачальныйОстаток", 0.0)) if account_sections else 0.0
        bal_end = float(account_sections[-1].get("КонечныйОстаток", 0.0)) if account_sections else 0.0

        date_start_str = header.get("ДатаНачала", account_sections[0].get("ДатаНачала") if account_sections else "")
        date_end_str = header.get("ДатаКонца", account_sections[-1].get("ДатаКонца") if account_sections else "")

        date_start = dateutil.parser.parse(date_start_str, dayfirst=True).date() if date_start_str else None

        transactions = []
        for d in doc_sections:
            doc_type = d.get("__doc_type__", "Платеж")
            doc_num = d.get("Номер", "")
            raw_date = d.get("Дата", "")
            doc_date = dateutil.parser.parse(raw_date, dayfirst=True).date() if raw_date else date_start

            amount = float(d.get("Сумма", 0.0))

            # Payment purpose concatenation (НазначениеПлатежа, НазначениеПлатежа1..10)
            purpose = d.get("НазначениеПлатежа", "")
            for i in range(1, 11):
                key = f"НазначениеПлатежа{i}"
                if d.get(key):
                    purpose += " " + d[key]
            purpose = purpose.strip()

            payer_acc = sanitize_account_number(d.get("ПлательщикРасчСчет") or d.get("ПлательщикСчет") or "")
            rec_acc = sanitize_account_number(d.get("ПолучательРасчСчет") or d.get("ПолучательСчет") or "")

            # Direction:
            # If payer account matches the statement account, money is leaving (negative amount)
            if payer_acc == account_number:
                line_amount = -amount
                counterparty_acc = rec_acc
                counterparty_name = d.get("Получатель1") or d.get("Получатель") or ""
                counterparty_inn = d.get("ПолучательИНН") or ""
            else:
                line_amount = amount
                counterparty_acc = payer_acc
                counterparty_name = d.get("Плательщик1") or d.get("Плательщик") or ""
                counterparty_inn = d.get("ПлательщикИНН") or ""

            raw_date_clean = raw_date.replace(".", "")
            unique_id = f"{doc_type}_{doc_num}_{raw_date_clean}_{abs(line_amount):.2f}_{counterparty_acc}"

            transactions.append({
                "date": doc_date,
                "amount": line_amount,
                "payment_ref": purpose or doc_num or doc_type,
                "ref": doc_num,
                "account_number": counterparty_acc,
                "partner_name": counterparty_name,
                "unique_import_id": unique_id,
                "inn": counterparty_inn if counterparty_inn not in ("", "0") else False,
            })

        stmt_vals = {
            "name": f"{account_number}: {date_start_str} - {date_end_str}",
            "date": date_start,
            "balance_start": bal_start,
            "balance_end_real": bal_end,
            "transactions": transactions,
        }

        currency_code = header.get("Валюта", "RUB")
        return currency_code, account_number, [stmt_vals]

    def _complete_stmts_vals(self, stmts_vals, journal, account_number):
        """Match partner by INN first, then fallback to account_number and name."""
        partner_obj = self.env["res.partner"]
        has_inn_field = "inn" in partner_obj._fields

        for statement in stmts_vals:
            for line_vals in statement.get("transactions", []):
                # 1. Match by INN if provided
                inn = line_vals.get("inn")
                if inn and not line_vals.get("partner_id"):
                    partner = False
                    if has_inn_field:
                        partner = partner_obj.search([("inn", "=", inn)], limit=1)
                    if not partner:
                        partner = partner_obj.search([("vat", "in", [inn, f"RU{inn}"])], limit=1)
                    if not partner:
                        partner = partner_obj.search([("vat", "ilike", inn)], limit=1)
                    if partner:
                        line_vals["partner_id"] = partner.id
                        line_vals["partner_name"] = partner.name

        # Call super which matches by bank account number via speeddict
        stmts_vals = super()._complete_stmts_vals(stmts_vals, journal, account_number)

        # 2. If still no partner matched, fallback to partner name
        for statement in stmts_vals:
            for line_vals in statement.get("transactions", []):
                # Clean up custom temporary key so create() on account.bank.statement.line doesn't fail
                line_vals.pop("inn", None)
                if not line_vals.get("partner_id") and line_vals.get("partner_name"):
                    raw_name = line_vals["partner_name"].strip()
                    # Try exact name match
                    partner = partner_obj.search([("name", "=ilike", raw_name)], limit=1)
                    if not partner:
                        # Clean company type prefixes like ООО, ЗАО, АО, ИП, "..."
                        cleaned_name = re.sub(
                            r'^(ООО|ЗАО|ОАО|ПАО|АО|ИП|Общество с ограниченной ответственностью|Индивидуальный предприниматель)\s*',
                            '',
                            raw_name,
                            flags=re.IGNORECASE,
                        ).strip(' "\'')
                        if cleaned_name and len(cleaned_name) >= 3:
                            partner = partner_obj.search([("name", "ilike", cleaned_name)], limit=1)
                    if partner:
                        line_vals["partner_id"] = partner.id

        return stmts_vals
