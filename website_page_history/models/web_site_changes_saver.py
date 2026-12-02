# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import AccessError, UserError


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
    lang = fields.Char(
        string='Language',
        readonly=True,
        index=True,
        default=lambda self: self.env.context.get('lang') or self.env.lang,
    )
    lang_name = fields.Char(
        string='Language Name',
        compute='_compute_lang_name',
    )

    def _compute_lang_name(self):
        for rec in self:
            if rec.lang:
                lang_rec = self.env['res.lang'].search([('code', '=', rec.lang)], limit=1)
                rec.lang_name = lang_rec.name if lang_rec else rec.lang
            else:
                rec.lang_name = ''

    def _compute_display_name(self):
        for rec in self:
            name = rec.page_id.name or rec.view_id.name or _("Change #%s", rec.id)
            date_str = fields.Datetime.to_string(rec.page_update_date) if rec.page_update_date else ""
            lang_str = f" [{rec.lang}]" if rec.lang else ""
            rec.display_name = f"{name} ({date_str}){lang_str}" if date_str else name

    def action_restore(self):
        self.ensure_one()
        if not self.env.user.has_group('website.group_website_restricted_editor'):
            raise AccessError(_("Access Denied: Only website restricted editors or designers can restore revisions."))

        if not self.view_id or not self.saved_data:
            raise UserError(_("Revision cannot be restored: view or data is missing."))

        target_lang = self.lang or self.env.context.get('lang') or self.env.lang
        self.view_id.sudo().with_context(lang=target_lang).write({'arch_base': self.saved_data})

        # Record this restoration in history
        self.sudo().create({
            'view_id': self.view_id.id,
            'saved_data': self.saved_data,
            'page_update_date': fields.Datetime.now(),
            'page_update_uid': self.env.uid,
            'page_id': self.page_id.id if self.page_id else (self.view_id.first_page_id.id if self.view_id.first_page_id else False),
            'lang': target_lang,
        })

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
