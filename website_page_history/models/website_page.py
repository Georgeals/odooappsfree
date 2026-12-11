# -*- coding: utf-8 -*-
import os
import time

from odoo import models, fields, api, _
from odoo.exceptions import AccessError
from odoo.addons.website.models.website_page import EXTENSION_TO_WEB_MIMETYPES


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

    def _is_content_manager_only(self):
        return (
            self.env.user.has_group('website_page_history.group_website_content_manager')
            and not self.env.user.has_group('website.group_website_designer')
        )

    @api.depends_context('uid')
    def _compute_can_publish(self):
        if self._is_content_manager_only():
            for record in self:
                record.can_publish = False
        else:
            super()._compute_can_publish()

    def website_publish_button(self):
        if not self.env.su and self._is_content_manager_only():
            raise AccessError(_("Content Managers are not allowed to publish or unpublish pages."))
        return super().website_publish_button()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and self._is_content_manager_only():
            for vals in vals_list:
                if vals.get('is_published') or vals.get('website_published'):
                    raise AccessError(_("Content Managers can only create unpublished pages."))
                vals['is_published'] = False
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and self._is_content_manager_only():
            if 'is_published' in vals or 'website_published' in vals:
                raise AccessError(_("Content Managers are not allowed to publish or unpublish pages."))
        return super().write(vals)

    def _get_response_raw(self, request):
        response = super()._get_response_raw(request)
        if response is not None:
            return response

        # Allow Content Managers to view and edit unpublished pages instead of getting 404
        if (
            self._is_content_manager_only()
            and (
                self.website_id
                or self.view_id.id == self.env['ir.ui.view'].with_context(
                    website_id=request.website.id
                )._get_cached_template_info(self.view_id.key)['id']
            )
        ):
            req_page = request.httprequest.path
            _, ext = os.path.splitext(req_page)
            response = request.render(self.view_id.id, {
                'main_object': self,
            }, mimetype=EXTENSION_TO_WEB_MIMETYPES.get(ext, 'text/html'))
            response.time = time.time()
            return response

        return None

    def _check_designer_permission(self):
        if not self.env.user.has_group('website.group_website_designer'):
            raise AccessError(_("Access Denied: Only Website Editors and Designers can access Version History."))

    def action_changes_view(self):
        self._check_designer_permission()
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

    @api.model
    def action_open_version_history(self, website_id=None, main_object_model=None, main_object_id=None, view_xmlid=None, path=None):
        """Return act_window for List of changes for page from Website This page > Version History menu."""
        self._check_designer_permission()

        page = None
        view = None

        if main_object_model == 'website.page' and main_object_id:
            page = self.browse(main_object_id).exists()
            if page:
                view = page.view_id

        if not view and view_xmlid:
            view = self.env['ir.ui.view'].search([
                ('key', '=', view_xmlid),
                '|', ('website_id', '=', website_id), ('website_id', '=', False)
            ], order='website_id desc', limit=1)
            if view and not page:
                page = view.first_page_id or self.search([('view_id', '=', view.id)], limit=1)

        if not page and not view and path:
            norm_path = path if path.startswith('/') else '/' + path
            domain = [('url', '=', norm_path)]
            if website_id:
                domain = ['|', ('website_id', '=', website_id), ('website_id', '=', False)] + domain
            page = self.search(domain, order='website_id desc', limit=1)
            if page:
                view = page.view_id

        if page and view:
            domain = ['|', ('page_id', '=', page.id), ('view_id', '=', view.id)]
        elif page:
            domain = [('page_id', '=', page.id)]
        elif view:
            domain = [('view_id', '=', view.id)]
        else:
            domain = [('id', '=', 0)]

        target_name = page.name if page else (view.name if view else (path or _('Page')))
        return {
            "name": _("List of changes for page '%s'") % target_name,
            "type": "ir.actions.act_window",
            "res_model": "website.changes.saver",
            "views": [[False, "list"], [False, "form"]],
            "domain": domain,
            "context": {
                'default_page_id': page.id if page else False,
                'default_view_id': view.id if view else False,
            },
        }

    @api.depends('changes_ids')
    def _compute_changes_count(self):
        for page in self:
            page.changes_count = len(page.changes_ids)
