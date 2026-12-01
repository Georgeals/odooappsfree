# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import AccessError, UserError
from odoo.addons.html_editor.models.diff_utils import generate_comparison, generate_unified_diff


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

    def _check_website_editor_permission(self):
        if not self.env.user.has_group('website.group_website_restricted_editor'):
            raise AccessError(_("Access Denied: Only website restricted editors or designers are allowed to access page history or restore revisions."))

    def action_changes_view(self):
        self._check_website_editor_permission()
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

    @api.model
    def get_page_history_data_for_frontend(self, website_id=None, main_object_model=None, main_object_id=None, view_xmlid=None, path=None, lang=None):
        """Find the matching website.page or ir.ui.view and return history metadata + revisions."""
        self._check_website_editor_permission()

        page = None
        view = None

        if main_object_model == 'website.page' and main_object_id:
            page = self.sudo().browse(main_object_id).exists()
            if page:
                view = page.view_id

        if not view and view_xmlid:
            view = self.env['ir.ui.view'].sudo().search([
                ('key', '=', view_xmlid),
                '|', ('website_id', '=', website_id), ('website_id', '=', False)
            ], order='website_id desc', limit=1)
            if view and not page:
                page = view.first_page_id or self.sudo().search([('view_id', '=', view.id)], limit=1)

        if not page and not view and path:
            norm_path = path if path.startswith('/') else '/' + path
            domain = [('url', '=', norm_path)]
            if website_id:
                domain = ['|', ('website_id', '=', website_id), ('website_id', '=', False)] + domain
            page = self.sudo().search(domain, order='website_id desc', limit=1)
            if page:
                view = page.view_id

        if not page and not view:
            return {
                'page_id': False,
                'page_name': '',
                'view_id': False,
                'current_content': '',
                'revisions': [],
            }

        # Fetch revisions for this page or view
        domain = []
        if page and view:
            domain = ['|', ('page_id', '=', page.id), ('view_id', '=', view.id)]
        elif page:
            domain = [('page_id', '=', page.id)]
        else:
            domain = [('view_id', '=', view.id)]

        changes = self.env['website.changes.saver'].search(domain, order='page_update_date desc, id desc')

        revisions = []
        for c in changes:
            update_date = c.page_update_date or c.create_date
            date_str = fields.Datetime.to_string(fields.Datetime.context_timestamp(self, update_date)) if update_date else ''
            user_name = c.page_update_uid.name or c.create_uid.name or _('Unknown')
            revisions.append({
                'revision_id': c.id,
                'create_date': date_str,
                'create_uid': c.page_update_uid.id or c.create_uid.id,
                'create_user_name': user_name,
                'lang': c.lang or '',
                'lang_name': c.lang_name or c.lang or '',
            })

        current_lang = lang or self.env.context.get('lang') or self.env.lang
        target_name = page.name if page else (view.name or view.key or _("Template #%s", view.id))
        current_content = view.with_context(lang=current_lang).arch_base if view else ''

        return {
            'page_id': page.id if page else False,
            'page_name': target_name,
            'view_id': view.id if view else False,
            'current_content': current_content or '',
            'revisions': revisions,
        }

    @api.model
    def get_page_history_revision_details(self, revision_id, page_id=None):
        """Return content of revision and visual comparison with current view in the revision language."""
        self._check_website_editor_permission()

        revision = self.env['website.changes.saver'].browse(revision_id)
        if not revision.exists():
            raise UserError(_("Revision #%s does not exist.") % revision_id)

        view = revision.view_id
        if not view:
            raise UserError(_("View for revision #%s not found.") % revision_id)

        target_lang = revision.lang or self.env.context.get('lang') or self.env.lang
        current_content = view.with_context(lang=target_lang).arch_base or ''
        restored_content = revision.saved_data or ''

        # generate_comparison(old_content, new_content) highlights additions in green and removals in red strikethrough
        comparison = generate_comparison(restored_content, current_content) if restored_content else ''

        return {
            'revision_id': revision.id,
            'content': restored_content,
            'comparison': comparison,
            'lang': revision.lang or '',
            'lang_name': revision.lang_name or revision.lang or '',
        }

    @api.model
    def action_restore_revision(self, revision_id, page_id=None):
        """Restore view arch to specified revision preserving language context."""
        self._check_website_editor_permission()

        revision = self.env['website.changes.saver'].browse(revision_id)
        if not revision.exists() or not revision.saved_data:
            raise UserError(_("Revision #%s cannot be restored: data is missing.") % revision_id)

        view = revision.view_id
        if not view:
            raise UserError(_("View for revision #%s not found.") % revision_id)

        target_lang = revision.lang or self.env.context.get('lang') or self.env.lang
        view.sudo().with_context(lang=target_lang).write({'arch_base': revision.saved_data})

        # Save this restoration in history
        associated_page_id = False
        if page_id:
            p = self.sudo().browse(page_id).exists()
            associated_page_id = p.id if p else False
        elif self and self.id:
            associated_page_id = self.id
        elif view.first_page_id:
            associated_page_id = view.first_page_id.id

        self.env['website.changes.saver'].sudo().create({
            'view_id': view.id,
            'saved_data': revision.saved_data,
            'page_update_date': fields.Datetime.now(),
            'page_update_uid': self.env.uid,
            'page_id': associated_page_id,
            'lang': target_lang,
        })
        return True

    # Standard html.field.history interface methods for full compatibility
    def html_field_history_get_content_at_revision(self, field_name, revision_id):
        self._check_website_editor_permission()
        self.ensure_one()
        if revision_id == -1:
            return self.view_id.arch_base or ''
        revision = self.env['website.changes.saver'].browse(revision_id)
        return revision.saved_data or ''

    def html_field_history_get_comparison_at_revision(self, field_name, revision_id):
        self._check_website_editor_permission()
        self.ensure_one()
        if revision_id == -1:
            return ''
        revision = self.env['website.changes.saver'].browse(revision_id)
        target_lang = revision.lang or self.env.context.get('lang') or self.env.lang
        current_content = self.view_id.with_context(lang=target_lang).arch_base or ''
        return generate_comparison(revision.saved_data or '', current_content)

    def html_field_history_get_unified_diff_at_revision(self, field_name, revision_id):
        self._check_website_editor_permission()
        self.ensure_one()
        if revision_id == -1:
            return ''
        revision = self.env['website.changes.saver'].browse(revision_id)
        target_lang = revision.lang or self.env.context.get('lang') or self.env.lang
        current_content = self.view_id.with_context(lang=target_lang).arch_base or ''
        return generate_unified_diff(current_content, revision.saved_data or '')
