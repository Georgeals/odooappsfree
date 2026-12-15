# -*- coding: utf-8 -*-
##############################################################################
#
#    ArtLineStudio Ltd.
#    Copyright (C) 2021-TODAY ArtLineStudio(<https://artlinespb.ru/>).
#    Author: George Yanguzov(<george@artlinespb.ru>)
#    License LGPL-3.0 or later (<http://www.gnu.org/licenses/lgpl>).
#
##############################################################################

from odoo import api, models, _
from odoo.exceptions import UserError


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    @api.ondelete(at_uninstall=False)
    def _unlink_except_linked_edi_document(self):
        linked_edi_documents = self.env['account.edi.document'].search([('attachment_id', 'in', self.ids)])
        if linked_edi_documents:
            raise UserError(_("You can't unlink an attachment being an EDI document."))
