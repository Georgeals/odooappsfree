# -*- coding: utf-8 -*-
# Copyright ArtLine Ltd <http://artlinespb.ru>, 2024-2026
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).
{
    'name': 'Website Page History',
    'summary': 'Save, compare and restore history of changes made through website editor',
    'category': 'Website',
    'version': '19.0.1.1.0',
    'author': 'ArtLine',
    'website': 'https://artlinespb.ru',
    'depends': [
        'website',
    ],
    'description': """
The module saves all changes made through the website editor, provides a Content Manager group,
and allows Website Editors and Designers to view, compare code diffs and restore previous page versions.
""",
    'data': [
        'security/website_page_history_security.xml',
        'security/ir.model.access.csv',
        'views/website_pages_views.xml',
        'views/website_changes_view.xml',
        'views/website_compare_wizard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'website_page_history/static/src/services/website_custom_menus.js',
        ],
    },
    'images': [
        'static/description/icon.png',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
    'post_init_hook': '_post_init_save_existing_pages',
}
