# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class Page(models.Model):
    _inherit = 'website.page'

    changes_ids = fields.One2many(
        comodel_name='website.changes.saver',
        inverse_name='page_id',
        string='Changes History',
    )
    changes_count = fields.Integer(
        string='Changes Count',
        compute='_compute_changes_count',
    )

    def action_changes_view(self):
        self.ensure_one()
        return {
            "name": _("List of changes for page '%s'") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "website.changes.saver",
            "views": [[False, "list"], [False, "form"]],
            'domain': [('page_id', '=', self.id)],
            'context': {
                'default_page_id': self.id,
                'default_view_id': self.view_id.id,
            },
        }

    @api.depends('changes_ids')
    def _compute_changes_count(self):
        for page in self:
            page.changes_count = len(page.changes_ids)
