# -*- encoding: utf-8 -*-
# Copyright ArtLineStudio Ltd, 2019 (<https://artline-erp.ru>)
# Author: George Yanguzov <info@artline-erp.ru>
# License AGPL-3.0 or later (<http://www.gnu.org/licenses/agpl>).

from odoo import models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    def _get_bank_statements_available_import_formats(self):
        res = super()._get_bank_statements_available_import_formats()
        res.append("1C")
        return res
