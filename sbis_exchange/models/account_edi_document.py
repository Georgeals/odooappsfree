# -*- coding: utf-8 -*-
##############################################################################
#
#    ArtLineStudio Ltd.
#    Copyright (C) 2021-TODAY ArtLineStudio(<https://artlinespb.ru/>).
#    Author: George Yanguzov(<george@artlinespb.ru>)
#    License LGPL-3.0 or later (<http://www.gnu.org/licenses/lgpl>).
#
##############################################################################

import uuid
from odoo import fields, models


class AccountEdiDocument(models.Model):
    _name = 'account.edi.document'
    _description = 'Electronic Document for an account.move'

    guid = fields.Char(string='GUID', default=lambda self: self.new_guid(), index=True)
    invoice_id = fields.Many2one('account.move', required=True, ondelete='cascade', index=True)
    attachment_id = fields.Many2one(
        'ir.attachment',
        index=True,
        help='The file generated when the invoice is sent.',
    )
    state = fields.Selection([
        ('to_send', 'To Send'),
        ('sent', 'Sent'),
        ('to_cancel', 'To Cancel'),
        ('cancelled', 'Cancelled'),
    ])
    error = fields.Html(help='The text of the last error that happened during Electronic Invoice operation.')
    name = fields.Char(related='attachment_id.name')

    def new_guid(self):
        return str(uuid.uuid4())
