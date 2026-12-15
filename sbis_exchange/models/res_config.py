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


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    sbis_edi_mode = fields.Selection(
        related='company_id.sbis_edi_mode',
        readonly=False,
    )
    sbis_login = fields.Char(
        related='company_id.sbis_login',
        readonly=False,
    )
    sbis_password = fields.Char(
        related='company_id.sbis_password',
        readonly=False,
    )
    sbis_number_account = fields.Char(
        related='company_id.sbis_number_account',
        readonly=False,
        help="If a user has access to multiple Saby accounts under one login/password, specify the account number here.",
    )
