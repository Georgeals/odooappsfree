# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class WebsiteChangesSaver(models.Model):
    _name = 'website.changes.saver'
    _description = 'Website Changes Saver'
    _order = 'page_update_date desc, id desc'

    page_id = fields.Many2one(
        'website.page',
        string='Page',
        readonly=True,
        ondelete='cascade',
        index=True,
    )
    view_id = fields.Many2one(
        'ir.ui.view',
        string='View',
        required=True,
        readonly=True,
        ondelete='cascade',
        index=True,
    )
    saved_data = fields.Text(
        string='Saved Data',
        required=True,
        readonly=True,
    )
    page_update_date = fields.Datetime(
        string='Update Date',
        readonly=True,
        default=fields.Datetime.now,
        index=True,
    )
    page_update_uid = fields.Many2one(
        'res.users',
        string='Updated By',
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )

    def _compute_display_name(self):
        for rec in self:
            name = rec.page_id.name or rec.view_id.name or _("Change #%s", rec.id)
            date_str = fields.Datetime.to_string(rec.page_update_date) if rec.page_update_date else ""
            rec.display_name = f"{name} ({date_str})" if date_str else name

    def action_restore(self):
        self.ensure_one()
        if self.view_id and self.saved_data:
            self.view_id.write({'arch_base': self.saved_data})
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Success"),
                    'message': _("Page version restored successfully."),
                    'type': 'success',
                    'sticky': False,
                    'next': {'type': 'ir.actions.act_window_close'},
                }
            }
