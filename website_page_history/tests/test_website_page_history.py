# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged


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
        details = self.page.get_page_history_revision_details(first_change.id)
        self.assertEqual(details['revision_id'], first_change.id)
        self.assertIn('First Edit', details['content'])
        # Comparison between first edit and current (second edit) should contain <added> and <removed>
        self.assertIn('<added>', details['comparison'])
        self.assertIn('<removed>', details['comparison'])

        # 4. Restore revision via action_restore_revision
        self.page.action_restore_revision(first_change.id)
        self.assertIn('First Edit', self.view.arch_base)

        # 5. Check html_field_history_* compatibility methods
        comp = self.page.html_field_history_get_comparison_at_revision('arch_base', second_change.id)
        self.assertTrue(len(comp) > 0)
