# -*- coding: utf-8 -*-
# Copyright ArtLine Ltd <http://artlinespb.ru>, 2024-2026
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).
{
    'name': 'Website Page History',
    'summary': 'Save and view history of changes made through website editor',
    'category': 'Website',
    'version': '19.0.1.0.0',
    'author': 'ArtLine',
    'website': 'https://artlinespb.ru',
    'depends': [
        'website',
    ],
    'description': """
The module saves all changes made through the website editor and allows viewing and restoring previous page versions.
""",
    'data': [
        'security/ir.model.access.csv',
        'views/website_pages_views.xml',
        'views/website_changes_view.xml',
    ],
    'assets': {
        'website.assets_editor': [
            'website_page_history/static/src/components/history_dialog/history_dialog.scss',
            'website_page_history/static/src/components/history_dialog/history_dialog.xml',
            'website_page_history/static/src/components/history_dialog/history_dialog.js',
            'website_page_history/static/src/services/website_custom_menus.js',
        ],
        'web.assets_backend': [
            'website_page_history/static/src/components/history_dialog/history_dialog.scss',
            'website_page_history/static/src/components/history_dialog/history_dialog.xml',
            'website_page_history/static/src/components/history_dialog/history_dialog.js',
            'website_page_history/static/src/services/website_custom_menus.js',
        ],
    },
    'images': [
        'static/description/icon.png',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
