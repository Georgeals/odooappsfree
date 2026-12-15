# Russia - Common Fields (`l10n_ru_common`)

Common Russian localization fields for Odoo 19 without dependencies on print report modules (`l10n_ru_utd`, `l10n_ru_schet_factura`, `l10n_ru_act`, etc.).

## Added Fields

- **`res.partner`**: `inn`, `kpp`, `okpo`, `egrul`, `lastname`, `firstname`, `middlename`
- **`res.company`**: `inn`, `kpp`, `okpo` (related to `partner_id`), `chief_id`, `accountant_id`
- **`res.country.state`**: `tax_regional_code`

## Utilities

- `QWebHelper` (`numer`, `address`, `get_inn`, `get_kpp`, `get_egrul`, `get_fio`)
