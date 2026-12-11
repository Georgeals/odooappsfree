# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged
from odoo.exceptions import AccessError, UserError


@tagged('post_install', '-at_install')
class TestWebsitePageHistory(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].get_current_website()
        cls.page = cls.env['website.page'].create({
            'name': 'Test History Page',
            'url': '/test-history-page',
            'type': 'qweb',
            'arch': '<t name="Test History Page" t-name="website.test_history_page">'
                    '<t t-call="website.layout">'
                    '<div id="wrap"><section><p id="test_p">Initial Content</p></section></div>'
                    '</t></t>',
            'website_id': cls.website.id,
            'is_published': True,
        })
        cls.view = cls.page.view_id

        cls.designer_group = cls.env.ref('website.group_website_designer')
        cls.content_manager_group = cls.env.ref('website_page_history.group_website_content_manager')
        cls.restricted_editor_group = cls.env.ref('website.group_website_restricted_editor')
        cls.base_user_group = cls.env.ref('base.group_user')
        cls.portal_group = cls.env.ref('base.group_portal')

        cls.designer_user = cls.env['res.users'].create({
            'name': 'Designer User',
            'login': 'designer_test_753',
            'email': 'designer753@example.com',
            'group_ids': [(6, 0, [cls.base_user_group.id, cls.designer_group.id])],
        })
        cls.content_manager_user = cls.env['res.users'].create({
            'name': 'Content Manager User',
            'login': 'cm_test_753',
            'email': 'cm753@example.com',
            'group_ids': [(6, 0, [cls.base_user_group.id, cls.content_manager_group.id])],
        })
        cls.restricted_editor_user = cls.env['res.users'].create({
            'name': 'Restricted Editor User',
            'login': 're_test_753',
            'email': 're753@example.com',
            'group_ids': [(6, 0, [cls.base_user_group.id, cls.restricted_editor_group.id])],
        })
        cls.portal_user = cls.env['res.users'].create({
            'name': 'Portal User',
            'login': 'portal_test_753',
            'email': 'portal753@example.com',
            'group_ids': [(6, 0, [cls.portal_group.id])],
        })

    def test_01_save_creates_history(self):
        """Saving a view via Website Builder creates a website.changes.saver snapshot."""
        self.view.save('<p id="test_p">Updated Content</p>', xpath="//p[@id='test_p']")
        self.page.invalidate_recordset(['changes_ids', 'changes_count'])
        self.assertTrue(self.page.changes_ids)
        self.assertIn('Updated Content', self.page.changes_ids[0].saved_data)

    def test_02_version_history_compare_restore_use_case(self):
        """Full use case for Editor and Designer: Version History -> Compare -> Restore."""
        # Step 1: Save v1 and v2
        self.view.with_user(self.designer_user).save('<p id="test_p">Version 1</p>', xpath="//p[@id='test_p']")
        self.page.invalidate_recordset(['changes_ids'])
        v1_change = self.page.changes_ids[0]

        self.view.with_user(self.designer_user).save('<p id="test_p">Version 2</p>', xpath="//p[@id='test_p']")
        self.assertIn('Version 2', self.view.arch_base)

        # Step 2: Open Version History from This page menu
        hist_action = self.env['website.page'].with_user(self.designer_user).action_open_version_history(
            website_id=self.website.id,
            main_object_model='website.page',
            main_object_id=self.page.id,
            path='/test-history-page',
        )
        self.assertEqual(hist_action['res_model'], 'website.changes.saver')
        matching = self.env['website.changes.saver'].with_user(self.designer_user).search(hist_action['domain'])
        self.assertIn(v1_change, matching)

        # Step 3: Click Compare on v1_change
        compare_action = v1_change.with_user(self.designer_user).action_compare()
        self.assertEqual(compare_action['res_model'], 'website.page.history.compare.wizard')
        self.assertEqual(compare_action['target'], 'new')

        wizard = self.env['website.page.history.compare.wizard'].with_user(self.designer_user).browse(compare_action['res_id'])
        self.assertTrue(wizard.has_diff)
        self.assertTrue(wizard.arch_diff)
        self.assertIn('<table class="diff"', wizard.arch_diff)
        self.assertIn('diff_chg', wizard.arch_diff)

        # Step 4: Click Restore on wizard
        restore_res = wizard.action_restore()
        self.assertEqual(restore_res['type'], 'ir.actions.client')
        self.view.invalidate_recordset(['arch_base'])
        self.assertIn('Version 1', self.view.arch_base)
        self.assertNotIn('Version 2', self.view.arch_base)

    def test_03_dynamic_template_version_history(self):
        """Version History -> Compare -> Restore works for templates without website.page."""
        dyn_view = self.env['ir.ui.view'].create({
            'name': 'Dynamic Template',
            'key': 'website.dynamic_tpl_753',
            'type': 'qweb',
            'arch': '<t name="Dynamic Template" t-name="website.dynamic_tpl_753">'
                    '<div><p id="dyn_p">Dyn V1</p></div></t>',
            'website_id': self.website.id,
        })
        dyn_view.with_user(self.designer_user).save('<p id="dyn_p">Dyn V1</p>', xpath="//p[@id='dyn_p']")
        v1 = self.env['website.changes.saver'].search([('view_id', '=', dyn_view.id)], limit=1)
        self.assertFalse(v1.page_id)

        dyn_view.with_user(self.designer_user).save('<p id="dyn_p">Dyn V2</p>', xpath="//p[@id='dyn_p']")

        hist_action = self.env['website.page'].with_user(self.designer_user).action_open_version_history(
            website_id=self.website.id,
            view_xmlid='website.dynamic_tpl_753',
            path='/shop/product/1',
        )
        revs = self.env['website.changes.saver'].with_user(self.designer_user).search(hist_action['domain'])
        self.assertIn(v1, revs)

        compare_action = v1.with_user(self.designer_user).action_compare()
        wiz = self.env['website.page.history.compare.wizard'].with_user(self.designer_user).browse(compare_action['res_id'])
        self.assertTrue(wiz.has_diff)
        wiz.action_restore()
        dyn_view.invalidate_recordset(['arch_base'])
        self.assertIn('Dyn V1', dyn_view.arch_base)

    def test_04_multilang_i18n_compare_restore(self):
        """Multi-language revisions preserve language context during save, compare and restore."""
        ru_lang = self.env['res.lang'].search([('code', '=', 'ru_RU')], limit=1)
        if not ru_lang:
            ru_lang = self.env['res.lang']._activate_lang('ru_RU')

        self.view.with_context(lang='en_US').save('<p id="test_p">English V1</p>', xpath="//p[@id='test_p']")
        self.page.invalidate_recordset(['changes_ids'])
        en_rev = self.page.changes_ids[0]
        self.assertEqual(en_rev.lang, 'en_US')

        self.view.with_context(lang='ru_RU').save('<p id="test_p">Русский V1</p>', xpath="//p[@id='test_p']")
        self.page.invalidate_recordset(['changes_ids'])
        ru_rev = self.page.changes_ids[0]
        self.assertEqual(ru_rev.lang, 'ru_RU')

        self.view.with_context(lang='ru_RU').save('<p id="test_p">Русский V2</p>', xpath="//p[@id='test_p']")

        compare_action = ru_rev.with_user(self.designer_user).action_compare()
        wiz = self.env['website.page.history.compare.wizard'].with_user(self.designer_user).browse(compare_action['res_id'])
        self.assertEqual(wiz.lang, 'ru_RU')
        self.assertTrue(wiz.has_diff)
        wiz.action_restore()
        self.page.invalidate_recordset(['changes_ids'])
        self.assertEqual(self.page.changes_ids[0].lang, 'ru_RU')

    def test_05_content_manager_permissions(self):
        """Content Manager: create unpublished & edit OK; publish, delete, Properties, History denied."""
        cm = self.content_manager_user
        Page = self.env['website.page'].with_user(cm)

        # 1. Can create new unpublished page
        new_page = Page.create({
            'name': 'CM Draft Page',
            'url': '/cm-draft-page',
            'type': 'qweb',
            'arch': '<t name="CM Draft Page" t-name="website.cm_draft_page">'
                    '<t t-call="website.layout"><div id="wrap"><p id="cm_p">Draft</p></div></t></t>',
            'website_id': self.website.id,
        })
        self.assertFalse(new_page.is_published)

        # 2. Can edit qWeb page view
        new_page.view_id.with_user(cm).save('<p id="cm_p">Edited Draft</p>', xpath="//p[@id='cm_p']")
        new_page.view_id.invalidate_recordset(['arch_base'])
        self.assertIn('Edited Draft', new_page.view_id.arch_base)

        # 3. Cannot create a published page
        with self.assertRaises(AccessError):
            Page.create({
                'name': 'CM Published Forbidden',
                'url': '/cm-published-forbidden',
                'type': 'qweb',
                'arch': '<t t-name="website.cm_pub_forb"><div/></t>',
                'website_id': self.website.id,
                'is_published': True,
            })

        # 4. Cannot publish an existing page
        with self.assertRaises(AccessError):
            new_page.write({'is_published': True})

        # 5. Cannot delete (unlink) pages or views
        with self.assertRaises(AccessError):
            new_page.unlink()
        with self.assertRaises(AccessError):
            new_page.view_id.with_user(cm).unlink()

        # 6. Cannot access This page > Properties (website.page.properties)
        with self.assertRaises(AccessError):
            self.env['website.page.properties'].with_user(cm).create({
                'target_model_id': new_page.id,
                'website_id': self.website.id,
            })

        # 7. Cannot access Version History (Editor and Designer only)
        with self.assertRaises(AccessError):
            Page.action_open_version_history(
                website_id=self.website.id,
                main_object_model='website.page',
                main_object_id=new_page.id,
            )
        with self.assertRaises(AccessError):
            self.env['website.changes.saver'].with_user(cm).search([])

    def test_06_restricted_editor_and_portal_denied(self):
        """Restricted Editor and Portal users cannot access Version History, Compare or Restore."""
        self.view.save('<p id="test_p">Rev</p>', xpath="//p[@id='test_p']")
        rev = self.env['website.changes.saver'].search([('view_id', '=', self.view.id)], limit=1)

        for user in (self.restricted_editor_user, self.portal_user):
            with self.assertRaises(AccessError):
                self.env['website.page'].with_user(user).action_open_version_history(
                    website_id=self.website.id,
                    main_object_model='website.page',
                    main_object_id=self.page.id,
                )
            with self.assertRaises(AccessError):
                self.env['website.changes.saver'].with_user(user).search([])
            with self.assertRaises(AccessError):
                rev.with_user(user).action_compare()
            with self.assertRaises(AccessError):
                rev.with_user(user).action_restore()
