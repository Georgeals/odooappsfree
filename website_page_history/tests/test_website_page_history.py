# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged
from odoo.exceptions import AccessError, UserError


@tagged('post_install', '-at_install')
class TestWebsitePageHistory(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].get_current_website()

        # Create a test view and page
        cls.view = cls.env['ir.ui.view'].create({
            'name': 'Test Page View',
            'type': 'qweb',
            'arch': '<t t-name="test_page_view"><div><p id="test_p">Original Content</p></div></t>',
            'key': 'website.test_page_view',
            'website_id': cls.website.id,
        })
        cls.page = cls.env['website.page'].create({
            'name': 'Test Page',
            'url': '/test-history-page',
            'view_id': cls.view.id,
            'website_id': cls.website.id,
        })

        # Test users
        cls.group_portal = cls.env.ref('base.group_portal')
        cls.group_user = cls.env.ref('base.group_user')
        cls.group_editor = cls.env.ref('website.group_website_restricted_editor')

        cls.user_portal = cls.env['res.users'].create({
            'name': 'Portal Test User',
            'login': 'portal_user_test',
            'email': 'portal@test.com',
            'group_ids': [(6, 0, [cls.group_portal.id])],
        })

        cls.user_employee_no_editor = cls.env['res.users'].create({
            'name': 'Employee No Editor Test User',
            'login': 'employee_no_editor_test',
            'email': 'employee@test.com',
            'group_ids': [(6, 0, [cls.group_user.id])],
        })

        cls.user_restricted_editor = cls.env['res.users'].create({
            'name': 'Restricted Editor Test User',
            'login': 'restricted_editor_test',
            'email': 'editor@test.com',
            'group_ids': [(6, 0, [cls.group_user.id, cls.group_editor.id])],
        })

    def test_save_creates_history(self):
        """Test that calling view.save creates a website.changes.saver record."""
        initial_history_count = len(self.page.changes_ids)

        new_html = '<p id="test_p">Updated Content V1</p>'
        self.view.save(new_html, xpath="//p[@id='test_p']")

        self.page.invalidate_recordset()
        self.assertEqual(len(self.page.changes_ids), initial_history_count + 1)
        self.assertEqual(self.page.changes_count, initial_history_count + 1)

        latest_change = self.page.changes_ids[0]
        self.assertEqual(latest_change.page_id, self.page)
        self.assertEqual(latest_change.view_id, self.view)
        self.assertIn('Updated Content V1', latest_change.saved_data)

    def test_action_restore(self):
        """Test that action_restore restores the saved view arch."""
        v1_html = '<p id="test_p">Version 1</p>'
        self.view.save(v1_html, xpath="//p[@id='test_p']")
        v1_record = self.page.changes_ids[0]

        v2_html = '<p id="test_p">Version 2</p>'
        self.view.save(v2_html, xpath="//p[@id='test_p']")
        self.assertIn('Version 2', self.view.arch_base)

        # Restore v1
        v1_record.action_restore()
        self.assertIn('Version 1', self.view.arch_base)

    def test_action_changes_view(self):
        """Test action_changes_view action format."""
        action = self.page.action_changes_view()
        self.assertEqual(action['res_model'], 'website.changes.saver')
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertIn(('page_id', '=', self.page.id), action['domain'])

    def test_frontend_history_api(self):
        """Test get_page_history_data_for_frontend and get_page_history_revision_details."""
        # Create two versions
        self.view.save('<p id="test_p">First Edit</p>', xpath="//p[@id='test_p']")
        first_change = self.page.changes_ids[0]

        self.view.save('<p id="test_p">Second Edit</p>', xpath="//p[@id='test_p']")
        second_change = self.page.changes_ids[0]

        # 1. Fetch frontend history by main_object
        data = self.env['website.page'].get_page_history_data_for_frontend(
            website_id=self.website.id,
            main_object_model='website.page',
            main_object_id=self.page.id,
        )
        self.assertEqual(data['page_id'], self.page.id)
        self.assertEqual(data['page_name'], self.page.name)
        self.assertTrue(len(data['revisions']) >= 2)
        rev_ids = [r['revision_id'] for r in data['revisions']]
        self.assertIn(first_change.id, rev_ids)
        self.assertIn(second_change.id, rev_ids)

        # 2. Fetch by path
        data_by_path = self.env['website.page'].get_page_history_data_for_frontend(
            website_id=self.website.id,
            path='/test-history-page',
        )
        self.assertEqual(data_by_path['page_id'], self.page.id)

        # 3. Revision details & comparison
        details = self.env['website.page'].get_page_history_revision_details(first_change.id)
        self.assertEqual(details['revision_id'], first_change.id)
        self.assertIn('First Edit', details['content'])
        self.assertIn('<added>', details['comparison'])
        self.assertIn('<removed>', details['comparison'])

        # 4. Restore revision via action_restore_revision
        self.env['website.page'].action_restore_revision(first_change.id, page_id=self.page.id)
        self.assertIn('First Edit', self.view.arch_base)

        # 5. Check html_field_history_* compatibility methods
        comp = self.page.html_field_history_get_comparison_at_revision('arch_base', second_change.id)
        self.assertTrue(len(comp) > 0)

    def test_security_portal_and_public_denied(self):
        """Portal and public users must NOT be allowed to access history or restore revisions."""
        self.view.save('<p id="test_p">Secured Content</p>', xpath="//p[@id='test_p']")
        change = self.page.changes_ids[0]

        # 1. Portal user calling get_page_history_data_for_frontend
        with self.assertRaises(AccessError):
            self.env['website.page'].with_user(self.user_portal).get_page_history_data_for_frontend(
                website_id=self.website.id,
                main_object_model='website.page',
                main_object_id=self.page.id,
            )

        # 2. Portal user calling get_page_history_revision_details
        with self.assertRaises(AccessError):
            self.env['website.page'].with_user(self.user_portal).get_page_history_revision_details(change.id)

        # 3. Portal user calling action_restore_revision
        with self.assertRaises(AccessError):
            self.env['website.page'].with_user(self.user_portal).action_restore_revision(change.id, page_id=self.page.id)

        # 4. Portal user calling action_restore on website.changes.saver
        with self.assertRaises(AccessError):
            change.with_user(self.user_portal).action_restore()

        # 5. Portal user reading website.changes.saver directly via ORM
        with self.assertRaises(AccessError):
            self.env['website.changes.saver'].with_user(self.user_portal).search([])

    def test_security_employee_without_editor_group_denied(self):
        """Standard employees without website restricted editor group must NOT be allowed."""
        self.view.save('<p id="test_p">Employee Test</p>', xpath="//p[@id='test_p']")
        change = self.page.changes_ids[0]

        with self.assertRaises(AccessError):
            self.env['website.page'].with_user(self.user_employee_no_editor).action_restore_revision(change.id)

        with self.assertRaises(AccessError):
            self.env['website.page'].with_user(self.user_employee_no_editor).get_page_history_data_for_frontend(
                website_id=self.website.id, path='/test-history-page'
            )

        with self.assertRaises(AccessError):
            change.with_user(self.user_employee_no_editor).action_restore()

    def test_security_restricted_editor_allowed(self):
        """Users with website.group_website_restricted_editor MUST be permitted."""
        self.view.save('<p id="test_p">Editor Allowed Content</p>', xpath="//p[@id='test_p']")
        change = self.page.changes_ids[0]

        data = self.env['website.page'].with_user(self.user_restricted_editor).get_page_history_data_for_frontend(
            website_id=self.website.id, main_object_model='website.page', main_object_id=self.page.id
        )
        self.assertTrue(len(data['revisions']) > 0)

        details = self.env['website.page'].with_user(self.user_restricted_editor).get_page_history_revision_details(change.id)
        self.assertEqual(details['revision_id'], change.id)

        restore_result = self.env['website.page'].with_user(self.user_restricted_editor).action_restore_revision(
            change.id, page_id=self.page.id
        )
        self.assertTrue(restore_result)

    def test_dynamic_page_template_history(self):
        """Dynamic pages (such as eCommerce product templates or blog views) without a website.page."""
        # Create an ir.ui.view representing a dynamic template (no first_page_id)
        dynamic_view = self.env['ir.ui.view'].create({
            'name': 'Dynamic Product Template View',
            'type': 'qweb',
            'arch': '<t t-name="dynamic_product_view"><div><h1 id="prod_title">Product X</h1><p id="prod_desc">Base Description</p></div></t>',
            'key': 'website_sale.test_dynamic_product',
            'website_id': self.website.id,
        })
        self.assertFalse(dynamic_view.first_page_id)

        # 1. Edit the dynamic view template
        dynamic_view.save('<p id="prod_desc">Edited Description V1</p>', xpath="//p[@id='prod_desc']")
        changes = self.env['website.changes.saver'].search([('view_id', '=', dynamic_view.id)])
        self.assertEqual(len(changes), 1)
        self.assertFalse(changes[0].page_id)
        self.assertEqual(changes[0].view_id, dynamic_view)

        # 2. Frontend queries by view_xmlid (even when main_object is a product.template)
        data = self.env['website.page'].get_page_history_data_for_frontend(
            website_id=self.website.id,
            main_object_model='product.template',
            main_object_id=9999,  # dynamic object id
            view_xmlid='website_sale.test_dynamic_product',
        )
        self.assertFalse(data['page_id'])
        self.assertEqual(data['view_id'], dynamic_view.id)
        self.assertEqual(len(data['revisions']), 1)
        self.assertEqual(data['revisions'][0]['revision_id'], changes[0].id)

        # 3. View details and diff
        details = self.env['website.page'].get_page_history_revision_details(changes[0].id)
        self.assertIn('Edited Description V1', details['content'])

        # 4. Save second edit and restore first edit
        dynamic_view.save('<p id="prod_desc">Edited Description V2</p>', xpath="//p[@id='prod_desc']")
        self.assertIn('Edited Description V2', dynamic_view.arch_base)

        self.env['website.page'].action_restore_revision(changes[0].id)
        self.assertIn('Edited Description V1', dynamic_view.arch_base)

    def test_multilang_i18n_support(self):
        """Test multi-language recording and language-preserved restoration."""
        # Activate second language if not already active
        ru_lang = self.env['res.lang'].search([('code', '=', 'ru_RU')], limit=1)
        if not ru_lang:
            ru_lang = self.env['res.lang']._activate_lang('ru_RU')

        # 1. Save in en_US
        self.view.with_context(lang='en_US').save('<p id="test_p">English Text</p>', xpath="//p[@id='test_p']")
        self.page.invalidate_recordset(['changes_ids'])
        en_change = self.page.changes_ids[0]
        self.assertEqual(en_change.lang, 'en_US')

        # 2. Save in ru_RU
        self.view.with_context(lang='ru_RU').save('<p id="test_p">Русский текст</p>', xpath="//p[@id='test_p']")
        self.page.invalidate_recordset(['changes_ids'])
        ru_change = self.page.changes_ids[0]
        self.assertEqual(ru_change.lang, 'ru_RU')

        # 3. Frontend data returns language codes
        data = self.env['website.page'].get_page_history_data_for_frontend(
            website_id=self.website.id,
            main_object_model='website.page',
            main_object_id=self.page.id,
        )
        rev_langs = [r['lang'] for r in data['revisions']]
        self.assertIn('en_US', rev_langs)
        self.assertIn('ru_RU', rev_langs)

        # 4. Restoring ru_RU revision preserves target language context
        self.env['website.page'].action_restore_revision(ru_change.id, page_id=self.page.id)
        self.page.invalidate_recordset(['changes_ids'])
        latest_restore_change = self.page.changes_ids[0]
        self.assertEqual(latest_restore_change.lang, 'ru_RU')

    def test_edge_cases_and_error_handling(self):
        """Test non-existent records, invalid IDs and empty inputs."""
        # 1. Invalid revision ID raises UserError
        with self.assertRaises(UserError):
            self.env['website.page'].get_page_history_revision_details(99999999)

        with self.assertRaises(UserError):
            self.env['website.page'].action_restore_revision(99999999)

        # 2. Unknown path or non-existent view returns clean empty data, no exception
        empty_data = self.env['website.page'].get_page_history_data_for_frontend(
            website_id=self.website.id,
            path='/non-existent-page-url-xyz',
            view_xmlid='non.existent.view.xmlid',
        )
        self.assertFalse(empty_data['page_id'])
        self.assertFalse(empty_data['view_id'])
        self.assertEqual(empty_data['revisions'], [])
