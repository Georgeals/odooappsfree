# -*- coding: utf-8 -*-
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    inn = fields.Char(string='INN', size=12)
    kpp = fields.Char(string='KPP', size=9)
    okpo = fields.Char(string='OKPO', size=14)
    egrul = fields.Char(string='EGRUL Address')
    lastname = fields.Char(string='Last Name')
    firstname = fields.Char(string='First Name')
    middlename = fields.Char(string='Patronymic')
