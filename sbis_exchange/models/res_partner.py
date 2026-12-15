# -*- coding: utf-8 -*-
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    invoice_sending_method = fields.Selection(
        selection_add=[('saby', 'by Saby')],
    )
    invoice_edi_format = fields.Selection(
        selection_add=[('saby_upd_5_03', 'Transfer Document - Version 5.03')],
    )
