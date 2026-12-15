# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCountryState(models.Model):
    _inherit = 'res.country.state'

    tax_regional_code = fields.Char(string='Tax Regional Code')
