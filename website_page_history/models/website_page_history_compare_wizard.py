# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.addons.base.models.ir_ui_view import get_diff
from odoo.http import request


class WebsitePageHistoryCompareWizard(models.TransientModel):
    _name = 'website.page.history.compare.wizard'
    _description = 'Compare and Restore Website Page Version'

    change_id = fields.Many2one(
        'website.changes.saver',
        string='Revision',
        required=True,
        readonly=True,
    )
    page_id = fields.Many2one(
        'website.page',
        related='change_id.page_id',
        string='Page',
        readonly=True,
    )
    view_id = fields.Many2one(
        'ir.ui.view',
        related='change_id.view_id',
        string='View',
        readonly=True,
    )
    view_name = fields.Char(
        related='view_id.name',
        string='View Name',
        readonly=True,
    )
    page_update_date = fields.Datetime(
        related='change_id.page_update_date',
        string='Revision Date',
        readonly=True,
    )
    page_update_uid = fields.Many2one(
        'res.users',
        related='change_id.page_update_uid',
        string='Updated By',
        readonly=True,
    )
    lang = fields.Char(
        related='change_id.lang',
        string='Language',
        readonly=True,
    )
    has_diff = fields.Boolean(compute='_compute_arch_diff')
    arch_diff = fields.Html(
        string='Architecture Diff',
        readonly=True,
        compute='_compute_arch_diff',
        sanitize_tags=False,
    )

    @api.depends('change_id', 'view_id')
    def _compute_arch_diff(self):
        for wiz in self:
            if not wiz.change_id or not wiz.view_id:
                wiz.arch_diff = False
                wiz.has_diff = False
                continue

            target_lang = wiz.lang or self.env.context.get('lang') or self.env.lang
            current_arch = wiz.view_id.with_context(lang=target_lang).arch or ''
            revision_arch = wiz.change_id.saved_data or ''

            current_label = f"{wiz.view_id.display_name} ({_('Current')})"
            rev_date = fields.Datetime.to_string(wiz.page_update_date) if wiz.page_update_date else ''
            rev_label = f"{wiz.view_id.display_name} ({rev_date})" if rev_date else _("Selected Revision")

            wiz.arch_diff = get_diff(
                (revision_arch, rev_label),
                (current_arch, current_label),
                custom_style=False,
                dark_color_scheme=bool(request and request.cookies.get('color_scheme') == 'dark'),
            )
            wiz.has_diff = current_arch != revision_arch

    def action_restore(self):
        self.ensure_one()
        return self.change_id.action_restore()
