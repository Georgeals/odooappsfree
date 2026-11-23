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
