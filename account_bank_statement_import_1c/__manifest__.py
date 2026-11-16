# -*- encoding: utf-8 -*-
# Copyright ArtLineStudio Ltd, 2019 (<https://artline-erp.ru>)
# Author: George Yanguzov <info@artline-erp.ru>
# License AGPL-3.0 or later (<http://www.gnu.org/licenses/agpl>).

{
    "name": "Bank Statement Import 1C",
    "version": "19.0.1.0.0",
    "category": "Accounting",
    "summary": "Import bank statements in 1C Client-Bank format (VTB, Sber, etc.)",
    "author": "ArtLine",
    "website": "https://artline-erp.ru/",
    "depends": [
        "account_statement_import_file",
    ],
    "data": [
        "wizards/account_bank_statement_import_1c_view.xml",
    ],
    "images": [
        "static/description/banner.png",
    ],
    "contributors": [
        "ArtLine <info@artline-erp.ru>",
    ],
    "installable": True,
    "license": "AGPL-3",
    "support": "info@artline-erp.ru",
}
