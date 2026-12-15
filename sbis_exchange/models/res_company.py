# -*- coding: utf-8 -*-
##############################################################################
#
#    ArtLineStudio Ltd.
#    Copyright (C) 2021-TODAY ArtLineStudio(<https://artlinespb.ru/>).
#    Author: George Yanguzov(<george@artlinespb.ru>)
#    License LGPL-3.0 or later (<http://www.gnu.org/licenses/lgpl>).
#
##############################################################################

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    sbis_edi_mode = fields.Selection(
        selection=[
            ('prod', 'Production'),
            ('test', 'Test'),
        ],
        string='Saby Environment',
        default='test',
        required=True,
    )
    sbis_login = fields.Char(string='Saby Login')
    sbis_password = fields.Char(string='Saby Password')
    sbis_number_account = fields.Char(string='Saby Account Number')
