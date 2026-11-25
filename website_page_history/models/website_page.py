# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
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

    @api.model
    def get_page_history_data_for_frontend(self, website_id=None, main_object_model=None, main_object_id=None, view_xmlid=None, path=None):
        """Find the matching website.page and return history metadata + revisions."""
        page = None
        if main_object_model == 'website.page' and main_object_id:
            page = self.browse(main_object_id).exists()

        if not page and view_xmlid:
            view = self.env['ir.ui.view'].search([
                ('key', '=', view_xmlid),
                '|', ('website_id', '=', website_id), ('website_id', '=', False)
            ], order='website_id desc', limit=1)
            if view:
                page = view.first_page_id or self.search([('view_id', '=', view.id)], limit=1)

        if not page and path:
            norm_path = path if path.startswith('/') else '/' + path
            domain = [('url', '=', norm_path)]
            if website_id:
                domain = ['|', ('website_id', '=', website_id), ('website_id', '=', False)] + domain
            page = self.search(domain, order='website_id desc', limit=1)

        if not page:
            return {
                'page_id': False,
                'page_name': '',
                'view_id': False,
                'current_content': '',
                'revisions': [],
            }

        # Fetch revisions for this page or view
        changes = self.env['website.changes.saver'].search([
            '|', ('page_id', '=', page.id), ('view_id', '=', page.view_id.id)
        ], order='page_update_date desc, id desc')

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
            })

        return {
            'page_id': page.id,
            'page_name': page.name,
            'view_id': page.view_id.id,
            'current_content': page.view_id.arch_base or '',
            'revisions': revisions,
        }

    def get_page_history_revision_details(self, revision_id):
        """Return content of revision and visual comparison with current view."""
        self.ensure_one()
        revision = self.env['website.changes.saver'].browse(revision_id)
        if not revision.exists():
            raise UserError(_("Revision #%s does not exist.") % revision_id)

        restored_content = revision.saved_data or ''
        current_content = self.view_id.arch_base or ''

        # generate_comparison(old_content, new_content) highlights additions in green and removals in red strikethrough
        comparison = generate_comparison(restored_content, current_content) if restored_content else ''

        return {
            'revision_id': revision.id,
            'content': restored_content,
            'comparison': comparison,
        }

    def action_restore_revision(self, revision_id):
        """Restore view arch to specified revision."""
        self.ensure_one()
        revision = self.env['website.changes.saver'].browse(revision_id)
        if not revision.exists() or not revision.saved_data:
            raise UserError(_("Revision #%s cannot be restored: data is missing.") % revision_id)

        view = self.view_id
        if not view:
            raise UserError(_("View for page '%s' not found.") % self.name)

        view.write({'arch_base': revision.saved_data})

        # Save this restoration in history
        self.env['website.changes.saver'].sudo().create({
            'view_id': view.id,
            'saved_data': revision.saved_data,
            'page_update_date': fields.Datetime.now(),
            'page_update_uid': self.env.uid,
            'page_id': self.id,
        })
        return True

    # Standard html.field.history interface methods for full compatibility
    def html_field_history_get_content_at_revision(self, field_name, revision_id):
        self.ensure_one()
        if revision_id == -1:
            return self.view_id.arch_base or ''
        revision = self.env['website.changes.saver'].browse(revision_id)
        return revision.saved_data or ''

    def html_field_history_get_comparison_at_revision(self, field_name, revision_id):
        self.ensure_one()
        if revision_id == -1:
            return ''
        revision = self.env['website.changes.saver'].browse(revision_id)
        return generate_comparison(revision.saved_data or '', self.view_id.arch_base or '')

    def html_field_history_get_unified_diff_at_revision(self, field_name, revision_id):
        self.ensure_one()
        if revision_id == -1:
            return ''
        revision = self.env['website.changes.saver'].browse(revision_id)
        return generate_unified_diff(self.view_id.arch_base or '', revision.saved_data or '')
