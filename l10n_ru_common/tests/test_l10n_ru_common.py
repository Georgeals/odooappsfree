# -*- coding: utf-8 -*-
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models.report_helper import QWebHelper


@tagged('post_install', '-at_install')
class TestL10nRuCommon(TransactionCase):

    def test_01_partner_and_company_fields(self):
        """Test Russian requisite fields on res.partner, res.company, and res.country.state."""
        partner = self.env['res.partner'].create({
            'name': 'Test LLC',
            'is_company': True,
            'inn': '7707083893',
            'kpp': '770701001',
            'okpo': '00032537',
            'egrul': '117997, Moscow, Vavilova 19',
        })
        self.assertEqual(partner.inn, '7707083893')
        self.assertEqual(partner.kpp, '770701001')

        company = self.env.company
        company.write({
            'inn': '7810000001',
            'kpp': '781001001',
            'chief_id': self.env.user.id,
            'accountant_id': self.env.user.id,
        })
        self.assertEqual(company.partner_id.inn, '7810000001')
        self.assertEqual(company.chief_id, self.env.user)

        state = self.env['res.country.state'].search([], limit=1)
        if state:
            state.tax_regional_code = '78'
            self.assertEqual(state.tax_regional_code, '78')

    def test_02_qweb_helper_edge_cases(self):
        """Test QWebHelper with empty, VAT-fallback, and IE name values."""
        empty_partner = self.env['res.partner'].create({'name': ''})
        self.assertEqual(QWebHelper.get_inn(empty_partner), '')
        self.assertEqual(QWebHelper.get_kpp(empty_partner), '')
        self.assertEqual(QWebHelper.address(empty_partner), '')
        self.assertEqual(QWebHelper.numer(''), '')
        self.assertEqual(QWebHelper.numer('INV/2026/00042'), '00042')

        vat_partner = self.env['res.partner'].create({
            'name': 'ИП Иванов Иван Иванович',
            'vat': 'RU781000000012',
        })
        self.assertEqual(QWebHelper.get_inn(vat_partner), '781000000012')
        self.assertEqual(QWebHelper.get_fio(vat_partner), ('Иванов', 'Иван', 'Иванович'))
