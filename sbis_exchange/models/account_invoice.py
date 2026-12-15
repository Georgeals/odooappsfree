# -*- coding: utf-8 -*-
##############################################################################
#
#    ArtLineStudio Ltd.
#    Copyright (C) 2021-TODAY ArtLineStudio(<https://artlinespb.ru/>).
#    Author: George Yanguzov(<george@artlinespb.ru>)
#    License LGPL-3.0 or later (<http://www.gnu.org/licenses/lgpl>).
#
##############################################################################

import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

from ..tools.sbis_api import SbisExchange, SbisApiError

_logger = logging.getLogger(__name__)

SABY_STATUS_SELECTION = [
    ('to_send', 'Queued'),
    ('0', '0 - Editing'),
    ('2', '2 - Invitation Sent'),
    ('3', '3 - Sent to Counterparty'),
    ('4', '4 - Delivered'),
    ('6', '6 - Error'),
    ('7', '7 - Signed by Counterparty'),
    ('9', '9 - Completed with Issues'),
    ('10', '10 - Processing / Signed by Company'),
    ('19', '19 - Revoked'),
    ('20', '20 - Deleted by Counterparty'),
    ('22', '22 - Cancelled'),
    ('23', '23 - Waiting for Signature'),
    ('27', '27 - Waiting for Cancellation'),
    ('40', '40 - Cancellation Refused'),
    ('error', 'Sending Error'),
]

SABY_TERMINAL_STATES = {'7', '9', '19', '20', '22'}


class AccountMove(models.Model):
    _inherit = 'account.move'

    edi_document_ids = fields.One2many(
        comodel_name='account.edi.document',
        inverse_name='invoice_id',
        string='Electronic Document for an Invoice',
    )
    edi_state = fields.Selection(
        selection=[
            ('to_send', 'To Send'),
            ('sent', 'Sent'),
            ('to_cancel', 'To Cancel'),
            ('cancelled', 'Cancelled'),
        ],
        string='Electronic invoicing',
        store=True,
        compute='_compute_edi_state',
        help='The aggregated state of all the EDIs of this invoice',
    )
    sbis_guid = fields.Char(string='Saby GUID', readonly=True, copy=False)
    sbis_url = fields.Char(string='Saby URL', readonly=True, copy=False)
    sbis_state = fields.Char(string='Saby Status Details', readonly=True, copy=False)
    sbis_move_state = fields.Selection(
        selection=SABY_STATUS_SELECTION,
        string='Saby Status',
        readonly=True,
        copy=False,
    )
    sbis_is_sent = fields.Boolean(
        string='Sent via Saby',
        compute='_compute_sbis_is_sent',
        store=True,
    )

    @api.depends('edi_document_ids.state')
    def _compute_edi_state(self):
        for move in self:
            all_states = set(move.edi_document_ids.mapped('state'))
            if all_states == {'sent'}:
                move.edi_state = 'sent'
            elif all_states == {'cancelled'}:
                move.edi_state = 'cancelled'
            elif 'to_send' in all_states:
                move.edi_state = 'to_send'
            elif 'to_cancel' in all_states:
                move.edi_state = 'to_cancel'
            else:
                move.edi_state = False

    @api.depends('sbis_guid', 'sbis_move_state')
    def _compute_sbis_is_sent(self):
        for move in self:
            move.sbis_is_sent = bool(move.sbis_guid) and move.sbis_move_state not in (False, 'to_send', 'error')

    def button_draft(self):
        if any(move.sbis_is_sent for move in self):
            raise UserError(_("You cannot reset to draft an invoice that has already been sent to Saby."))
        return super().button_draft()

    def open_sbis_url(self):
        self.ensure_one()
        if not self.sbis_url:
            raise UserError(_("Saby document link is not available yet."))
        return {
            'type': 'ir.actions.act_url',
            'name': 'Saby Document',
            'target': 'new',
            'url': self.sbis_url,
        }

    def _apply_saby_document_result(self, result):
        """Update invoice Saby fields from Saby API `Документ` response."""
        self.ensure_one()
        if not result:
            return
        state_obj = result.get('Состояние') or {}
        code = str(state_obj.get('Код', '')).strip()
        name = state_obj.get('Название') or ''
        desc = state_obj.get('Описание') or name
        valid_codes = {key for key, _label in SABY_STATUS_SELECTION}

        vals = {
            'sbis_url': result.get('СсылкаДляНашаОрганизация') or self.sbis_url,
            'sbis_state': desc or self.sbis_state,
        }
        if result.get('Идентификатор'):
            vals['sbis_guid'] = result['Идентификатор']
        if code in valid_codes:
            vals['sbis_move_state'] = code
        elif code:
            vals['sbis_move_state'] = '10'
        self.write(vals)

    def update_state_sbis(self):
        """Manually refresh Saby document status for selected invoices."""
        moves_by_company = {}
        for move in self.filtered(lambda m: m.sbis_guid):
            moves_by_company.setdefault(move.company_id, self.env['account.move'])
            moves_by_company[move.company_id] |= move

        for company, moves in moves_by_company.items():
            if not company.sbis_login or not company.sbis_password:
                raise UserError(_(
                    "Please configure Saby login and password for company '%s' in Accounting Settings.",
                    company.name,
                ))
            client = None
            try:
                client = SbisExchange(
                    company.sbis_login,
                    company.sbis_password,
                    mode=company.sbis_edi_mode or 'test',
                    account_number=company.sbis_number_account or None,
                )
                for move in moves:
                    result = client.read_document(move.sbis_guid)
                    move._apply_saby_document_result(result)
            except (SbisApiError, Exception) as e:
                raise UserError(str(e)) from e
            finally:
                if client:
                    try:
                        client.authexit()
                    except Exception:
                        _logger.warning("Failed to close Saby session cleanly", exc_info=True)

    @api.model
    def _cron_update_saby_statuses(self):
        """Daily cron job to poll Saby API for active sent documents."""
        moves = self.search([
            ('sbis_guid', '!=', False),
            ('sbis_move_state', 'not in', list(SABY_TERMINAL_STATES)),
        ])
        moves_by_company = {}
        for move in moves:
            moves_by_company.setdefault(move.company_id, self.env['account.move'])
            moves_by_company[move.company_id] |= move

        for company, company_moves in moves_by_company.items():
            if not company.sbis_login or not company.sbis_password:
                continue
            client = None
            try:
                client = SbisExchange(
                    company.sbis_login,
                    company.sbis_password,
                    mode=company.sbis_edi_mode or 'test',
                    account_number=company.sbis_number_account or None,
                )
                for move in company_moves:
                    try:
                        result = client.read_document(move.sbis_guid)
                        move._apply_saby_document_result(result)
                    except Exception as e:
                        _logger.warning("Failed to update Saby status for %s: %s", move.name, e)
            except Exception as e:
                _logger.warning("Failed to connect to Saby for company %s: %s", company.name, e)
            finally:
                if client:
                    try:
                        client.authexit()
                    except Exception:
                        pass
