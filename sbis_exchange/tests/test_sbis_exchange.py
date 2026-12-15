# -*- coding: utf-8 -*-
import xml.etree.ElementTree as ET
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..tools.xml_builder import build_utd_503_xml


class _MockResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


@tagged('post_install', '-at_install')
class TestSbisExchange(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'name': 'Test Seller LLC',
            'inn': '7707083893',
            'kpp': '770701001',
            'sbis_edi_mode': 'test',
            'sbis_login': 'seller_login',
            'sbis_password': 'seller_password',
            'sbis_number_account': 'ACC-001',
            'zip': '190000',
            'city': 'Saint Petersburg',
            'street': 'Nevsky pr., 1',
        })
        cls.partner_org = cls.env['res.partner'].create({
            'name': 'OOO Buyer',
            'is_company': True,
            'inn': '7810000001',
            'kpp': '781001001',
            'invoice_sending_method': 'saby',
            'invoice_edi_format': 'saby_upd_5_03',
            'zip': '191000',
            'city': 'Saint Petersburg',
            'street': 'Sadovaya, 10',
        })
        cls.partner_no_inn = cls.env['res.partner'].create({
            'name': 'OOO No Requisites',
            'is_company': True,
            'invoice_sending_method': 'saby',
            'invoice_edi_format': 'saby_upd_5_03',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Consulting Service',
            'type': 'service',
            'list_price': 1000.0,
        })

    def _create_posted_invoice(self, partner=None):
        partner = partner or self.partner_org
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'invoice_date': '2026-12-14',
            'invoice_line_ids': [
                (0, 0, {
                    'product_id': self.product.id,
                    'name': 'Consulting Service',
                    'quantity': 2.0,
                    'price_unit': 1000.0,
                }),
                (0, 0, {
                    'display_type': 'line_section',
                    'name': 'Section Header',
                }),
            ],
        })
        invoice.action_post()
        return invoice

    def test_01_l10n_ru_common_fields_and_edi_doc(self):
        """Test l10n_ru_common fields, account.edi.document, and attachment delete guard."""
        self.assertEqual(self.company.inn, '7707083893')
        self.assertEqual(self.company.kpp, '770701001')

        invoice = self._create_posted_invoice()
        att = self.env['ir.attachment'].create({
            'name': 'test_edi.xml',
            'datas': b'dGVzdA==',
            'type': 'binary',
        })
        doc = self.env['account.edi.document'].create({
            'invoice_id': invoice.id,
            'attachment_id': att.id,
            'state': 'to_send',
        })
        self.assertIsInstance(doc.guid, str)
        self.assertEqual(invoice.edi_state, 'to_send')
        with self.assertRaises(UserError):
            att.unlink()

    def test_02_test_and_prod_endpoints(self):
        """Test SbisExchange switches between test (fix-online) and prod (online) URLs."""
        called_urls = []

        def fake_post(url, headers=None, json=None, timeout=None):
            called_urls.append((url, json))
            if json['method'] == 'СБИС.Аутентифицировать':
                return _MockResponse({'result': 'sess-1'})
            return _MockResponse({'result': None})

        from ..tools.sbis_api import SbisExchange
        with patch('odoo.addons.sbis_exchange.tools.sbis_api.requests.post', side_effect=fake_post):
            client_test = SbisExchange('u', 'p', mode='test', account_number='ACC-1')
            self.assertEqual(client_test.url_auth, 'https://fix-online.sbis.ru/auth/service/')
            self.assertEqual(client_test.url_service, 'https://fix-online.sbis.ru/service/?srv=1')
            self.assertEqual(called_urls[0][1]['params']['Параметр']['НомерАккаунта'], 'ACC-1')

            client_prod = SbisExchange('u', 'p', mode='prod')
            self.assertEqual(client_prod.url_auth, 'https://online.sbis.ru/auth/service/')
            self.assertEqual(client_prod.url_service, 'https://online.sbis.ru/service/?srv=1')

    def test_03_xml_503_generation(self):
        """Test UTD 5.03 XML generation in WINDOWS-1251 without section lines."""
        invoice = self._create_posted_invoice()
        fname, xml_bytes, doc_guid = build_utd_503_xml(invoice, 'EDO_COMP', 'EDO_PARTNER')
        self.assertTrue(fname.startswith('ON_NSCHFDOPPR_EDO_PARTNER_EDO_COMP_'))
        self.assertTrue(fname.endswith('.xml'))
        self.assertTrue(doc_guid)

        root = ET.fromstring(xml_bytes.decode('WINDOWS-1251'))
        self.assertEqual(root.attrib['ВерсФорм'], '5.03')
        doc_el = root.find('Документ')
        self.assertEqual(doc_el.attrib['КНД'], '1115131')
        sved_tov = root.findall('.//СведТов')
        self.assertEqual(len(sved_tov), 1)
        self.assertEqual(sved_tov[0].attrib['НомСтр'], '1')

    def test_04_send_wizard_xml_only_happy_path_and_draft_lock(self):
        """Test Send wizard shows only 1 XML file, sends to Saby, updates status, and blocks reset to draft."""
        invoice = self._create_posted_invoice()
        wizard = self.env['account.move.send.wizard'].with_context(
            active_model='account.move',
            active_ids=[invoice.id],
        ).create({})

        self.assertIn('saby', wizard.sending_method_checkboxes)
        self.assertIn('(Test)', wizard.sending_method_checkboxes['saby']['label'])
        self.assertTrue(wizard.sending_method_checkboxes['saby']['checked'])

        # Only 1 XML attachment placeholder, no PDF
        attachments = wizard.mail_attachments_widget
        self.assertEqual(len(attachments), 1)
        self.assertTrue(attachments[0]['name'].endswith('.xml'))
        self.assertEqual(attachments[0]['mimetype'], 'application/xml')

        def fake_post(url, headers=None, json=None, timeout=None):
            method = json.get('method')
            if method == 'СБИС.Аутентифицировать':
                return _MockResponse({'result': 'sess-ok'})
            if method == 'СБИС.ИнформацияОКонтрагенте':
                return _MockResponse({'result': {'Идентификатор': 'EDO-ID-1'}})
            if method == 'СБИС.ЗаписатьДокумент':
                return _MockResponse({
                    'result': {
                        'Идентификатор': 'SBIS-GUID-1',
                        'СсылкаДляНашаОрганизация': 'https://fix-online.sbis.ru/doc/1',
                        'Состояние': {'Код': '3', 'Название': 'Отправлен', 'Описание': 'Отправлен контрагенту'},
                    }
                })
            if method == 'СБИС.Выход':
                return _MockResponse({'result': None})
            return _MockResponse({})

        with patch('odoo.addons.sbis_exchange.tools.sbis_api.requests.post', side_effect=fake_post):
            wizard.action_send_and_print()

        self.assertEqual(invoice.sbis_guid, 'SBIS-GUID-1')
        self.assertEqual(invoice.sbis_url, 'https://fix-online.sbis.ru/doc/1')
        self.assertEqual(invoice.sbis_move_state, '3')
        self.assertTrue(invoice.sbis_is_sent)
        self.assertTrue(invoice.is_move_sent)
        self.assertFalse(self.env['account.move.send']._is_applicable_to_move('saby', invoice))

        # Cannot reset to draft after sending to Saby
        with self.assertRaises(UserError):
            invoice.button_draft()

    def test_05_alternative_a1_missing_partner_data(self):
        """Test alert and validation when partner is missing INN/KPP."""
        invoice = self._create_posted_invoice(partner=self.partner_no_inn)
        send_model = self.env['account.move.send']
        self.assertFalse(send_model._is_applicable_to_move('saby', invoice))

        moves_data = {invoice: {'sending_methods': {'saby'}, 'invoice_edi_format': 'saby_upd_5_03'}}
        alerts = send_model._get_alerts(invoice, moves_data)
        self.assertIn('sbis_exchange_configure_partner', alerts)

    def test_06_alternative_a2_a3_api_error_single_and_batch(self):
        """Test API error handling in single send (chatter + UserError) and batch send (chatter + red banner)."""
        inv_single = self._create_posted_invoice()
        inv_batch = self._create_posted_invoice()

        def fake_post_error(url, headers=None, json=None, timeout=None):
            method = json.get('method')
            if method == 'СБИС.Аутентифицировать':
                return _MockResponse({'result': 'sess-ok'})
            if method == 'СБИС.ИнформацияОКонтрагенте':
                return _MockResponse({'result': {'Идентификатор': 'EDO-ID-1'}})
            if method == 'СБИС.ЗаписатьДокумент':
                return _MockResponse({'error': {'code': -32000, 'message': 'Invalid XML payload'}})
            return _MockResponse({'result': None})

        # Single send (allow_raising=True)
        with patch('odoo.addons.sbis_exchange.tools.sbis_api.requests.post', side_effect=fake_post_error):
            with self.assertRaises(UserError) as ctx:
                self.env['account.move.send']._generate_and_send_invoices(
                    inv_single, sending_methods={'saby'}, allow_raising=True
                )
        self.assertIn('Invalid XML payload', str(ctx.exception))

        # Batch send (allow_raising=False)
        with patch('odoo.addons.sbis_exchange.tools.sbis_api.requests.post', side_effect=fake_post_error):
            self.env['account.move.send']._generate_and_send_invoices(
                inv_batch, sending_methods={'saby'}, allow_raising=False
            )
        self.assertEqual(inv_batch.sbis_move_state, 'error')
        self.assertTrue(any('Invalid XML payload' in (m.body or '') for m in inv_batch.message_ids))

    def test_07_daily_cron_and_multi_company(self):
        """Test daily cron updates document statuses across multiple companies."""
        company_b = self.env['res.company'].create({
            'name': 'Company B LLC',
            'sbis_edi_mode': 'prod',
            'sbis_login': 'comp_b_login',
            'sbis_password': 'comp_b_password',
        })
        inv_a = self._create_posted_invoice()
        inv_a.write({'sbis_guid': 'GUID-A', 'sbis_move_state': '3'})

        # Create invoice in Company B using company_b journal
        journal_b = self.env['account.journal'].search([
            ('company_id', '=', company_b.id),
            ('type', '=', 'sale'),
        ], limit=1)
        if not journal_b:
            acc_rev = self.env['account.account'].create({
                'name': 'Sales B',
                'code': '900001',
                'account_type': 'income',
                'company_ids': [(4, company_b.id)],
            })
            acc_rec = self.env['account.account'].create({
                'name': 'Receivable B',
                'code': '120001',
                'account_type': 'asset_receivable',
                'reconcile': True,
                'company_ids': [(4, company_b.id)],
            })
            self.partner_org.with_company(company_b).property_account_receivable_id = acc_rec
            journal_b = self.env['account.journal'].create({
                'name': 'Customer Invoices B',
                'type': 'sale',
                'code': 'INVB',
                'company_id': company_b.id,
                'default_account_id': acc_rev.id,
            })
        inv_b = self.env['account.move'].with_company(company_b).create({
            'move_type': 'out_invoice',
            'company_id': company_b.id,
            'journal_id': journal_b.id,
            'partner_id': self.partner_org.id,
            'invoice_date': '2026-12-14',
            'invoice_date_due': '2026-12-14',
            'invoice_line_ids': [(0, 0, {'name': 'Service B', 'quantity': 1.0, 'price_unit': 500.0})],
        })
        inv_b.action_post()
        inv_b.write({'sbis_guid': 'GUID-B', 'sbis_move_state': '10'})

        seen_calls = []

        def fake_cron_post(url, headers=None, json=None, timeout=None):
            seen_calls.append((url, json.get('method')))
            method = json.get('method')
            if method == 'СБИС.Аутентифицировать':
                return _MockResponse({'result': f'sess-{url}'})
            if method == 'СБИС.ПрочитатьДокумент':
                guid = json['params']['Документ']['Идентификатор']
                return _MockResponse({
                    'result': {
                        'Идентификатор': guid,
                        'Состояние': {'Код': '7', 'Название': 'Выполнение завершено успешно', 'Описание': 'Подписан'},
                    }
                })
            return _MockResponse({'result': None})

        with patch('odoo.addons.sbis_exchange.tools.sbis_api.requests.post', side_effect=fake_cron_post):
            self.env['account.move']._cron_update_saby_statuses()

        self.assertEqual(inv_a.sbis_move_state, '7')
        self.assertEqual(inv_b.sbis_move_state, '7')
        self.assertTrue(any('fix-online.sbis.ru' in u for u, _ in seen_calls))
        self.assertTrue(any('online.sbis.ru' in u and 'fix-online' not in u for u, _ in seen_calls))
