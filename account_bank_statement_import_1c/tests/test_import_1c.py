# -*- encoding: utf-8 -*-
# Copyright ArtLineStudio Ltd, 2019 (<https://artline-erp.ru>)
# Author: George Yanguzov <info@artline-erp.ru>
# License AGPL-3.0 or later (<http://www.gnu.org/licenses/agpl>).

import base64
from odoo.tests import common
from odoo.tools.misc import file_path


class TestBankStatementImport1C(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.journal_model = cls.env["account.journal"]
        cls.statement_model = cls.env["account.bank.statement"]
        cls.statement_import_model = cls.env["account.statement.import"]

        cls.currency_rub = cls.env["res.currency"].with_context(active_test=False).search([("name", "=", "RUB")], limit=1)
        if not cls.currency_rub:
            cls.currency_rub = cls.env["res.currency"].create({
                "name": "RUB",
                "symbol": "руб.",
            })
        cls.currency_rub.write({"active": True})

        # Test liquidity account
        cls.account_bank1 = cls.env["account.account"].search([
            ("code", "=", "TEST101401"),
            ("company_ids", "in", cls.env.company.id),
        ], limit=1)
        if not cls.account_bank1:
            cls.account_bank1 = cls.env["account.account"].create({
                "name": "Test Bank Account 1",
                "code": "TEST101401",
                "account_type": "asset_cash",
                "company_ids": [cls.env.company.id],
            })

        # Test Bank account 1 (matches test_file/kl_to_1c.txt)
        cls.bank_account1 = cls.env["res.partner.bank"].search([
            ("sanitized_acc_number", "=", "40702810307000011111"),
            ("partner_id", "=", cls.env.company.partner_id.id),
        ], limit=1)
        if not cls.bank_account1:
            cls.bank_account1 = cls.env["res.partner.bank"].create({
                "acc_number": "40702810307000011111",
                "partner_id": cls.env.company.partner_id.id,
            })
        cls.journal1 = cls.journal_model.search([("code", "=", "TB1")], limit=1)
        if not cls.journal1:
            cls.journal1 = cls.journal_model.create({
                "name": "Test Bank 1",
                "code": "TB1",
                "type": "bank",
                "currency_id": cls.currency_rub.id,
                "bank_account_id": cls.bank_account1.id,
                "default_account_id": cls.account_bank1.id,
            })

        # Test Bank account 2 (for multi-section test)
        cls.account_bank2 = cls.env["account.account"].search([
            ("code", "=", "TEST101402"),
            ("company_ids", "in", cls.env.company.id),
        ], limit=1)
        if not cls.account_bank2:
            cls.account_bank2 = cls.env["account.account"].create({
                "name": "Test Bank Account 2",
                "code": "TEST101402",
                "account_type": "asset_cash",
                "company_ids": [cls.env.company.id],
            })

        cls.bank_account2 = cls.env["res.partner.bank"].search([
            ("sanitized_acc_number", "=", "40702810307000022222"),
            ("partner_id", "=", cls.env.company.partner_id.id),
        ], limit=1)
        if not cls.bank_account2:
            cls.bank_account2 = cls.env["res.partner.bank"].create({
                "acc_number": "40702810307000022222",
                "partner_id": cls.env.company.partner_id.id,
            })
        cls.journal2 = cls.journal_model.search([("code", "=", "TB2")], limit=1)
        if not cls.journal2:
            cls.journal2 = cls.journal_model.create({
                "name": "Test Bank 2",
                "code": "TB2",
                "type": "bank",
                "currency_id": cls.currency_rub.id,
                "bank_account_id": cls.bank_account2.id,
                "default_account_id": cls.account_bank2.id,
            })

        # Test partner to check INN matching
        cls.test_partner_inn = cls.env["res.partner"].search([("vat", "=", "7728533333")], limit=1)
        if not cls.test_partner_inn:
            cls.test_partner_inn = cls.env["res.partner"].create({
                "name": "ЗАО Регистратор",
                "vat": "7728533333",
            })

    def setUp(self):
        super().setUp()
        stmts = self.env["account.bank.statement"].search([
            ("journal_id", "in", [self.journal1.id, self.journal2.id])
        ])
        if stmts:
            stmts.unlink()
        lines = self.env["account.bank.statement.line"].search([
            ("journal_id", "in", [self.journal1.id, self.journal2.id])
        ])
        if lines:
            lines.statement_id = False
            lines.unlink()

    def test_01_synthetic_import_kl_to_1c(self):
        """Test importing standard synthetic sample statement kl_to_1c.txt."""
        sample_path = file_path("account_bank_statement_import_1c/test_file/kl_to_1c.txt")
        with open(sample_path, "rb") as f:
            data = f.read()

        wizard = self.statement_import_model.with_context(journal_id=self.journal1.id).create({
            "statement_file": base64.b64encode(data),
            "statement_filename": "kl_to_1c.txt",
        })
        result = wizard._import_file()
        statement_ids = result.get("statement_ids", [])
        self.assertTrue(statement_ids, "No statements created from sample 1C file")

        statement = self.statement_model.browse(statement_ids[0])
        self.assertEqual(len(statement.line_ids), 4, "Expected 4 transactions in sample file")
        self.assertAlmostEqual(statement.balance_start, 170809.45, places=2)
        self.assertAlmostEqual(statement.balance_end_real, 193783.45, places=2)

        # Check partner matching by INN for doc #9
        line_doc9 = statement.line_ids.filtered(lambda l: l.ref == "9")
        self.assertTrue(line_doc9, "Doc #9 not found")
        self.assertEqual(line_doc9.partner_id.id, self.test_partner_inn.id, "Partner should be matched by INN")
        self.assertAlmostEqual(line_doc9.amount, -1000.00, places=2)

    def test_02_multisection_statement(self):
        """Test importing multi-section statement with day-by-day balance sections."""
        multisection_content = (
            "1CClientBankExchange\r\n"
            "ВерсияФормата=1.02\r\n"
            "Кодировка=Windows\r\n"
            "ДатаНачала=20.01.2015\r\n"
            "ДатаКонца=22.01.2015\r\n"
            "РасчСчет=40702810307000022222\r\n"
            "СекцияРасчСчет\r\n"
            "ДатаНачала=20.01.2015\r\n"
            "ДатаКонца=20.01.2015\r\n"
            "РасчСчет=40702810307000022222\r\n"
            "НачальныйОстаток=50000.00\r\n"
            "ВсегоПоступило=0.00\r\n"
            "ВсегоСписано=5000.00\r\n"
            "КонечныйОстаток=45000.00\r\n"
            "КонецРасчСчет\r\n"
            "СекцияДокумент=Платежное поручение\r\n"
            "Номер=101\r\n"
            "Дата=20.01.2015\r\n"
            "Сумма=5000.00\r\n"
            "ПлательщикРасчСчет=40702810307000022222\r\n"
            "ПлательщикИНН=7810011111\r\n"
            "ПолучательРасчСчет=40702810500014433333\r\n"
            "ПолучательИНН=7728533333\r\n"
            "НазначениеПлатежа=Тестовый платеж день 1\r\n"
            "КонецДокумента\r\n"
            "СекцияРасчСчет\r\n"
            "ДатаНачала=21.01.2015\r\n"
            "ДатаКонца=21.01.2015\r\n"
            "РасчСчет=40702810307000022222\r\n"
            "НачальныйОстаток=45000.00\r\n"
            "ВсегоПоступило=15000.00\r\n"
            "ВсегоСписано=0.00\r\n"
            "КонечныйОстаток=60000.00\r\n"
            "КонецРасчСчет\r\n"
            "СекцияДокумент=Платежное поручение\r\n"
            "Номер=102\r\n"
            "Дата=21.01.2015\r\n"
            "Сумма=15000.00\r\n"
            "ПлательщикРасчСчет=40702810500014433333\r\n"
            "ПлательщикИНН=7728533333\r\n"
            "ПолучательРасчСчет=40702810307000022222\r\n"
            "ПолучательИНН=7810011111\r\n"
            "НазначениеПлатежа=Тестовое поступление день 2\r\n"
            "КонецДокумента\r\n"
            "КонецФайла\r\n"
        ).encode("cp1251")

        wizard = self.statement_import_model.with_context(journal_id=self.journal2.id).create({
            "statement_file": base64.b64encode(multisection_content),
            "statement_filename": "multisection_test.txt",
        })
        result = wizard._import_file()
        statement_ids = result.get("statement_ids", [])
        self.assertTrue(statement_ids, "No statements created from multi-section statement")

        statement = self.statement_model.browse(statement_ids[0])
        self.assertEqual(len(statement.line_ids), 2, "Expected 2 transactions across days")
        self.assertAlmostEqual(statement.balance_start, 50000.00, places=2)
        self.assertAlmostEqual(statement.balance_end_real, 60000.00, places=2)

    def test_03_utf8_encoding_detection(self):
        """Test importing 1C statement encoded in UTF-8 (with BOM)."""
        sample_path = file_path("account_bank_statement_import_1c/test_file/kl_to_1c.txt")
        with open(sample_path, "rb") as f:
            cp1251_data = f.read()

        utf8_text = cp1251_data.decode("cp1251").replace("Кодировка=Windows", "Кодировка=UTF-8")
        utf8_bom_bytes = "\ufeff".encode("utf-8") + utf8_text.encode("utf-8")

        wizard = self.statement_import_model.with_context(journal_id=self.journal1.id).create({
            "statement_file": base64.b64encode(utf8_bom_bytes),
            "statement_filename": "kl_to_1c_utf8.txt",
        })
        result = wizard._import_file()
        statement_ids = result.get("statement_ids", [])
        self.assertTrue(statement_ids, "Failed to import UTF-8 encoded statement")

        statement = self.statement_model.browse(statement_ids[0])
        self.assertEqual(len(statement.line_ids), 4)
