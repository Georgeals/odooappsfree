# -*- coding: utf-8 -*-
{
    'name': 'Saby (SBIS) Exchange',
    'summary': 'Electronic Document Interchange (EDI) integration with Saby (SBIS) for Odoo 19',
    'description': 'Send electronic invoices (UTD 5.03 XML) via Saby (SBIS) API, track document statuses, and support multi-company and test/production environments.',
    'author': 'ArtLine',
    'company': 'ArtLineStudio LTD',
    'website': 'https://artline-erp.ru/modul-integracii-sbis',
    'category': 'Accounting/Localizations/EDI',
    'version': '19.0.2.0.0',
    'depends': [
        'base',
        'account',
        'l10n_ru_common',
    ],
    'license': 'LGPL-3',
    'images': ['static/description/icon.png'],
    'data': [
        'security/ir.model.access.csv',
        'data/ir_cron_data.xml',
        'views/res_config_settings_views.xml',
        'views/res_partner_views.xml',
        'views/account_move_views.xml',
    ],
    'installable': True,
}
