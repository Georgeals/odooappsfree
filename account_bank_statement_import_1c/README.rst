====================================
Import bank statements «1C» format
====================================

This module allows you to import bank statements from "1C:Client-Bank" format in Odoo 19 Community.

Supported Banks & Formats:
--------------------------
* Standard 1CClientBankExchange format (TXT)
* Multi-section statements (Sberbank, VTB, Tinkoff, Alfa, etc.)
* Auto-detection of encodings (UTF-8, UTF-8 with BOM, Windows-1251, CP866)
* Automatic partner resolution by INN / VAT, bank account number, and sanitized name
* Automatic concatenation of multi-line payment purposes (НазначениеПлатежа)

Dependencies:
-------------
* OCA ``account_statement_import_file``
* OCA ``account_statement_base``
* OCA ``account_reconcile_oca``
