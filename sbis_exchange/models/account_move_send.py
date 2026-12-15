# -*- coding: utf-8 -*-
##############################################################################
#
#    ArtLineStudio Ltd.
#    Copyright (C) 2021-TODAY ArtLineStudio(<https://artlinespb.ru/>).
#    Author: George Yanguzov(<george@artlinespb.ru>)
#    License LGPL-3.0 or later (<http://www.gnu.org/licenses/lgpl>).
#
##############################################################################

import base64
import logging
from markupsafe import Markup

from odoo import api, models, _
from odoo.addons.l10n_ru_common.models.report_helper import QWebHelper

from ..tools.sbis_api import SbisExchange, SbisApiError
from ..tools.xml_builder import build_utd_503_xml

_logger = logging.getLogger(__name__)


class AccountMoveSend(models.AbstractModel):
    _inherit = 'account.move.send'

    # -------------------------------------------------------------------------
    # HELPERS
    # -------------------------------------------------------------------------

    @api.model
    def _get_saby_partner_missing_fields(self, partner):
        """Return list of missing identification field descriptions for a partner."""
        missing = []
        inn = QWebHelper.get_inn(partner)
        if not inn or len(inn) not in (10, 12):
            missing.append(_("INN (10 or 12 digits)"))
        elif len(inn) == 10 and not QWebHelper.get_kpp(partner):
            missing.append(_("KPP (9 digits for legal entity)"))
        return missing

    @api.model
    def _is_applicable_to_company(self, method, company):
        if method == 'saby':
            return bool(company.sbis_login and company.sbis_password)
        return super()._is_applicable_to_company(method, company)

    @api.model
    def _is_applicable_to_move(self, method, move, **move_data):
        if method == 'saby':
            partner = move.partner_id.commercial_partner_id
            return all([
                move.is_sale_document(include_receipts=True),
                self._is_applicable_to_company('saby', move.company_id),
                not move.sbis_is_sent,
                not self._get_saby_partner_missing_fields(partner),
            ])
        return super()._is_applicable_to_move(method, move, **move_data)

    @api.model
    def _get_default_sending_methods(self, move) -> set:
        default_sending_methods = super()._get_default_sending_methods(move)
        if self._is_applicable_to_move('saby', move):
            partner_method = move.commercial_partner_id.with_company(move.company_id).invoice_sending_method
            if partner_method == 'saby':
                default_sending_methods.add('saby')
        return default_sending_methods

    @api.model
    def _get_default_invoice_edi_format(self, move, **kwargs) -> str:
        if 'saby' in kwargs.get('sending_methods', []):
            partner_fmt = move.commercial_partner_id.with_company(move.company_id).invoice_edi_format
            return partner_fmt or 'saby_upd_5_03'
        return super()._get_default_invoice_edi_format(move, **kwargs)

    # -------------------------------------------------------------------------
    # ALERTS (Alternative A1)
    # -------------------------------------------------------------------------

    def _get_alerts(self, moves, moves_data):
        alerts = super()._get_alerts(moves, moves_data)

        saby_target_moves = moves.filtered(
            lambda m: 'saby' in moves_data[m]['sending_methods']
            or m.commercial_partner_id.with_company(m.company_id).invoice_sending_method == 'saby'
        )
        if not saby_target_moves:
            return alerts

        # Check company credentials
        unconfigured_companies = saby_target_moves.company_id.filtered(
            lambda c: not (c.sbis_login and c.sbis_password)
        )
        if unconfigured_companies:
            alerts['sbis_exchange_configure_company'] = {
                'message': _(
                    "Please configure Saby API credentials for company: %s.",
                    ', '.join(unconfigured_companies.mapped('name')),
                ),
                'action_text': _("Open Settings"),
                'action': {
                    'type': 'ir.actions.act_url',
                    'url': '/odoo/settings',
                    'target': 'self',
                },
            }

        # Check partner identification data (INN / KPP)
        invalid_partners = self.env['res.partner']
        missing_details = set()
        for move in saby_target_moves:
            partner = move.partner_id.commercial_partner_id
            missing = self._get_saby_partner_missing_fields(partner)
            if missing:
                invalid_partners |= partner
                missing_details.update(missing)

        if invalid_partners:
            alerts['sbis_exchange_configure_partner'] = {
                'message': _(
                    "Missing partner identification data for Saby: %s.",
                    ', '.join(sorted(missing_details)),
                ),
                'action_text': _("View Partner(s)"),
                'action': invalid_partners._get_records_action(name=_("Check Partner(s)")),
            }

        return alerts

    # -------------------------------------------------------------------------
    # ATTACHMENTS & PDF SKIP (1 XML ONLY)
    # -------------------------------------------------------------------------

    @api.model
    def _display_attachments_widget(self, edi_format=None, sending_methods=None):
        return (
            super()._display_attachments_widget(edi_format=edi_format, sending_methods=sending_methods)
            or edi_format == 'saby_upd_5_03'
            or 'saby' in (sending_methods or [])
        )

    @api.model
    def _get_placeholder_mail_attachments_data(self, move, invoice_edi_format=None, extra_edis=None, pdf_report=None):
        if invoice_edi_format == 'saby_upd_5_03' and move.is_sale_document(include_receipts=True):
            safe_name = (move.name or 'invoice').replace('/', '_')
            xml_filename = f"ON_NSCHFDOPPR_{safe_name}.xml"
            return [{
                'id': f'placeholder_{xml_filename}',
                'name': xml_filename,
                'mimetype': 'application/xml',
                'placeholder': True,
            }]
        return super()._get_placeholder_mail_attachments_data(
            move,
            invoice_edi_format=invoice_edi_format,
            extra_edis=extra_edis,
            pdf_report=pdf_report,
        )

    @api.model
    def _prepare_invoice_pdf_report(self, invoices_data):
        non_saby_only = {}
        for invoice, data in invoices_data.items():
            if 'saby' in data.get('sending_methods', set()) and 'email' not in data.get('sending_methods', set()):
                data.setdefault('proforma_pdf_attachment', self.env['ir.attachment'])
                data.setdefault('proforma_pdf_attachment_values', {})
            else:
                non_saby_only[invoice] = data
        if non_saby_only:
            super()._prepare_invoice_pdf_report(non_saby_only)

    @api.model
    def _hook_invoice_document_after_pdf_report_render(self, invoice, invoice_data):
        if 'saby' in invoice_data.get('sending_methods', set()) and 'email' not in invoice_data.get('sending_methods', set()):
            return
        return super()._hook_invoice_document_after_pdf_report_render(invoice, invoice_data)

    # -------------------------------------------------------------------------
    # ERROR HANDLING (Alternatives A2 & A3)
    # -------------------------------------------------------------------------

    def _hook_if_errors(self, moves_data, allow_raising=True):
        saby_failed_moves = self.env['account.move']
        for move, move_data in moves_data.items():
            if 'saby' in move_data.get('sending_methods', set()) and move_data.get('error'):
                saby_failed_moves |= move
                error_html = self._format_error_html(move_data['error'])
                if allow_raising:
                    move.message_post(body=error_html)
                    # Persist error in chatter/status before UserError rolls back the HTTP transaction
                    try:
                        with self.env.registry.cursor() as err_cr:
                            err_env = api.Environment(err_cr, self.env.uid, self.env.context)
                            committed_move = err_env['account.move'].browse(move.id).exists()
                            if committed_move:
                                committed_move.sbis_move_state = 'error'
                                committed_move.message_post(body=error_html)
                                err_cr.commit()
                    except Exception:
                        _logger.warning("Failed to persist Saby error log in separate cursor", exc_info=True)

        if saby_failed_moves:
            saby_failed_moves.sbis_move_state = 'error'

        return super()._hook_if_errors(moves_data, allow_raising=allow_raising)

    # -------------------------------------------------------------------------
    # SABY WEB SERVICE SENDING
    # -------------------------------------------------------------------------

    def _call_web_service_after_invoice_pdf_render(self, invoices_data):
        super()._call_web_service_after_invoice_pdf_render(invoices_data)

        saby_invoices = {}
        for invoice, invoice_data in invoices_data.items():
            if 'saby' not in invoice_data.get('sending_methods', set()):
                continue
            if invoice_data.get('error') or invoice.sbis_is_sent:
                continue
            partner = invoice.partner_id.commercial_partner_id
            missing = self._get_saby_partner_missing_fields(partner)
            if missing:
                invoice.sbis_move_state = 'error'
                invoice_data['error'] = {
                    'error_title': _("Missing partner identification data for Saby:"),
                    'errors': missing,
                }
                continue
            saby_invoices.setdefault(invoice.company_id, []).append((invoice, invoice_data))

        for company, items in saby_invoices.items():
            if not company.sbis_login or not company.sbis_password:
                for invoice, invoice_data in items:
                    invoice.sbis_move_state = 'error'
                    invoice_data['error'] = {
                        'error_title': _("Saby API credentials are not configured for company %s.", company.name),
                    }
                continue

            client = None
            try:
                client = SbisExchange(
                    company.sbis_login,
                    company.sbis_password,
                    mode=company.sbis_edi_mode or 'test',
                    account_number=company.sbis_number_account or None,
                )
            except (SbisApiError, Exception) as e:
                for invoice, invoice_data in items:
                    invoice.sbis_move_state = 'error'
                    invoice_data['error'] = {
                        'error_title': _("Saby authentication failed:"),
                        'errors': [str(e)],
                    }
                continue

            try:
                company_info = client.counterparty_information(company.partner_id, 'organization')
                company_edo_id = company_info.get('Идентификатор') or ''

                for invoice, invoice_data in items:
                    try:
                        partner = invoice.partner_id.commercial_partner_id
                        inn = QWebHelper.get_inn(partner)
                        cp_type = 'individual_entrepreneur' if len(inn) == 12 else 'organization'
                        partner_info = client.counterparty_information(partner, cp_type)
                        partner_edo_id = partner_info.get('Идентификатор') or ''

                        xml_filename, xml_bytes, doc_guid = build_utd_503_xml(
                            invoice,
                            company_edo_id=company_edo_id,
                            partner_edo_id=partner_edo_id,
                        )
                        result = client.write_document(
                            invoice,
                            xml_bytes,
                            xml_filename,
                            attachment_guid=doc_guid,
                        )

                        # Create EDI document & attachment
                        edi_doc = self.env['account.edi.document'].create({
                            'guid': doc_guid,
                            'invoice_id': invoice.id,
                            'state': 'sent',
                        })
                        att = self.env['ir.attachment'].create({
                            'name': xml_filename,
                            'res_id': edi_doc.id,
                            'res_model': edi_doc._name,
                            'datas': base64.b64encode(xml_bytes),
                            'mimetype': 'application/xml',
                            'type': 'binary',
                        })
                        edi_doc.attachment_id = att.id

                        invoice._apply_saby_document_result(result)
                        if not invoice.sbis_move_state or invoice.sbis_move_state in ('to_send', 'error'):
                            invoice.sbis_move_state = '3'
                        invoice.is_move_sent = True

                        msg_body = Markup("<p>%s</p>") % _(
                            "The invoice has been sent to Saby (SBIS). Attached XML:"
                        )
                        invoice.with_context(no_document=True).message_post(
                            body=msg_body,
                            attachments=[(xml_filename, xml_bytes)],
                        )
                    except (SbisApiError, Exception) as e:
                        invoice.sbis_move_state = 'error'
                        invoice_data['error'] = {
                            'error_title': _("Error while sending invoice via Saby:"),
                            'errors': [str(e)],
                        }
            finally:
                if client:
                    try:
                        client.authexit()
                    except Exception:
                        _logger.warning("Failed to close Saby session cleanly", exc_info=True)
