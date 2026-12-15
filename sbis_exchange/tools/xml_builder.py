# -*- coding: utf-8 -*-
##############################################################################
#
#    ArtLineStudio Ltd.
#    Copyright (C) 2021-TODAY ArtLineStudio(<https://artlinespb.ru/>).
#    Author: George Yanguzov(<george@artlinespb.ru>)
#    License LGPL-3.0 or later (<http://www.gnu.org/licenses/lgpl>).
#
##############################################################################

import re
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime

from odoo import fields
from odoo.addons.l10n_ru_common.models.report_helper import QWebHelper

SVOEDOTPR_ATTR = {
    'ИННЮЛ': '7605016030',
    'ИдЭДО': '2BE',
    'НаимОрг': 'ООО "Компания "Тензор"',
}
RUSSIA_CODE = '643'
FORMAT_VERSION_503 = '5.03'


def _document_number(invoice):
    numeration = re.findall(r'\d+$', invoice.name or '')
    return numeration[0] if numeration else (invoice.name or '----')


def _partner_type(partner):
    inn = QWebHelper.get_inn(partner)
    if not partner.is_company:
        return 'individual'
    if len(inn) == 12:
        return 'individual_entrepreneur'
    if len(inn) == 10:
        return 'organization'
    return 'unknown'


def _tax_rate_label(line):
    percent_taxes = line.tax_ids.filtered(lambda t: t.amount_type == 'percent')
    if not percent_taxes:
        return 'без НДС'
    rate = sum(percent_taxes.mapped('amount'))
    if rate == 0:
        return '0%'
    if float(rate).is_integer():
        return f'{int(rate)}%'
    return f'{rate:g}%'


def _set_party_xml(cp_type, partner, parent_el):
    id_sv = ET.SubElement(parent_el, 'ИдСв')
    inn = QWebHelper.get_inn(partner)
    if cp_type == 'organization':
        sv_ul = ET.SubElement(id_sv, 'СвЮЛУч')
        sv_ul.attrib['ИННЮЛ'] = inn
        sv_ul.attrib['КПП'] = QWebHelper.get_kpp(partner)
        sv_ul.attrib['НаимОрг'] = partner.name or ''
    elif cp_type == 'individual_entrepreneur':
        sv_ip = ET.SubElement(id_sv, 'СвИП')
        sv_ip.attrib['ИННФЛ'] = inn
        fio = ET.SubElement(sv_ip, 'ФИО')
        last_name, first_name, middle_name = QWebHelper.get_fio(partner)
        fio.attrib['Фамилия'] = last_name
        fio.attrib['Имя'] = first_name
        if middle_name:
            fio.attrib['Отчество'] = middle_name
    else:
        sv_fl = ET.SubElement(id_sv, 'СвФЛУчастФХЖ')
        fio = ET.SubElement(sv_fl, 'ФИО')
        last_name, first_name, _middle = QWebHelper.get_fio(partner)
        fio.attrib['Фамилия'] = last_name
        fio.attrib['Имя'] = first_name

    addr = ET.SubElement(parent_el, 'Адрес')
    addr_inf = ET.SubElement(addr, 'АдрИнф')
    addr_inf.attrib['КодСтр'] = RUSSIA_CODE
    addr_inf.attrib['АдрТекст'] = QWebHelper.get_egrul(partner) or QWebHelper.address(partner) or partner.name or ''


def build_utd_503_xml(invoice, company_edo_id='', partner_edo_id='', doc_guid=None):
    """Build UTD XML (ON_NSCHFDOPPR, version 5.03) encoded in WINDOWS-1251.

    Returns (filename, xml_bytes, doc_guid).
    """
    doc_guid = doc_guid or str(uuid.uuid4())
    datepart = fields.Date.context_today(invoice).strftime('%Y%m%d')
    ident_otprav = company_edo_id or QWebHelper.get_inn(invoice.company_id) or 'SENDER'
    ident_poluch = partner_edo_id or QWebHelper.get_inn(invoice.partner_id.commercial_partner_id) or 'RECEIVER'
    idfile = f'ON_NSCHFDOPPR_{ident_poluch}_{ident_otprav}_{datepart}_{doc_guid}'

    root = ET.Element('Файл')
    root.attrib['ИдФайл'] = idfile
    root.attrib['ВерсПрог'] = 'Odoo 19 Saby'
    root.attrib['ВерсФорм'] = FORMAT_VERSION_503

    sv_uch = ET.SubElement(root, 'СвУчДокОбор')
    sv_uch.attrib['ИдОтпр'] = ident_otprav
    sv_uch.attrib['ИдПол'] = ident_poluch
    sv_oed = ET.SubElement(sv_uch, 'СвОЭДОтпр')
    sv_oed.attrib['ИдЭДО'] = SVOEDOTPR_ATTR['ИдЭДО']
    sv_oed.attrib['ИННЮЛ'] = SVOEDOTPR_ATTR['ИННЮЛ']
    sv_oed.attrib['НаимОрг'] = SVOEDOTPR_ATTR['НаимОрг']

    now = datetime.now()
    doc_el = ET.SubElement(root, 'Документ')
    doc_el.attrib['КНД'] = '1115131'
    doc_el.attrib['Функция'] = 'СЧФДОП'
    doc_el.attrib['ПоФактХЖ'] = (
        'Документ об отгрузке товаров (выполнении работ), передаче имущественных прав (документ об оказании услуг)'
    )
    doc_el.attrib['НаимДокОпр'] = (
        'Документ об отгрузке товаров (выполнении работ), передаче имущественных прав (документ об оказании услуг)'
    )
    doc_el.attrib['ДатаИнфПр'] = now.strftime('%d.%m.%Y')
    doc_el.attrib['ВремИнфПр'] = now.strftime('%H.%M.%S')
    doc_el.attrib['НаимЭконСубСост'] = invoice.company_id.name or ''

    inv_date = invoice.invoice_date or invoice.date or fields.Date.context_today(invoice)
    doc_num = _document_number(invoice)
    sv_sf = ET.SubElement(doc_el, 'СвСчФакт')
    sv_sf.attrib['НомерДок'] = doc_num
    sv_sf.attrib['ДатаДок'] = inv_date.strftime('%d.%m.%Y')

    # СвПрод
    sv_prod = ET.SubElement(sv_sf, 'СвПрод')
    _set_party_xml(_partner_type(invoice.company_id.partner_id), invoice.company_id.partner_id, sv_prod)

    # ГрузОт
    gruz_ot = ET.SubElement(sv_sf, 'ГрузОт')
    on_zhe = ET.SubElement(gruz_ot, 'ОнЖе')
    on_zhe.text = 'он же'

    # ГрузПолуч
    partner = invoice.partner_id.commercial_partner_id
    partner_shipping = partner
    if invoice.partner_shipping_id and invoice.partner_shipping_id.name:
        partner_shipping = invoice.partner_shipping_id.commercial_partner_id
    gruz_pol = ET.SubElement(sv_sf, 'ГрузПолуч')
    _set_party_xml(_partner_type(partner_shipping), partner_shipping, gruz_pol)

    # СвПокуп + ДокПодтвОтгр
    sv_pokup = ET.SubElement(sv_sf, 'СвПокуп')
    _set_party_xml(_partner_type(partner), partner, sv_pokup)
    doc_podtv = ET.SubElement(sv_sf, 'ДокПодтвОтгр')
    doc_podtv.attrib['НаимДокОтгр'] = 'УПД'
    doc_podtv.attrib['НомДокОтгр'] = doc_num
    doc_podtv.attrib['ДатаДокОтгр'] = inv_date.strftime('%d.%m.%Y')

    # ТаблСчФакт
    tabl = ET.SubElement(doc_el, 'ТаблСчФакт')
    product_lines = invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
    for idx, line in enumerate(product_lines, start=1):
        sved = ET.SubElement(tabl, 'СведТов')
        sved.attrib['НомСтр'] = str(idx)
        sved.attrib['НаимТов'] = line.name or ''
        sved.attrib['ОКЕИ_Тов'] = '796'
        sved.attrib['КолТов'] = str(line.quantity)
        price_no_tax = line.price_subtotal / line.quantity if line.quantity else 0.0
        sved.attrib['ЦенаТов'] = f'{price_no_tax:.2f}'
        sved.attrib['СтТовБезНДС'] = f'{line.price_subtotal:.2f}'
        sved.attrib['НалСт'] = _tax_rate_label(line)
        sved.attrib['СтТовУчНал'] = f'{line.price_total:.2f}'

        acciz = ET.SubElement(sved, 'Акциз')
        bacciz = ET.SubElement(acciz, 'БезАкциз')
        bacciz.text = 'без акциза'

        sumnal = ET.SubElement(sved, 'СумНал')
        rsumnal = ET.SubElement(sumnal, 'СумНал')
        rsumnal.text = f'{(line.price_total - line.price_subtotal):.2f}'

        dop = ET.SubElement(sved, 'ДопСведТов')
        dop.attrib['НаимЕдИзм'] = line.product_uom_id.name or ''
        if line.product_id.default_code:
            dop.attrib['КодТов'] = line.product_id.default_code

    vsego = ET.SubElement(tabl, 'ВсегоОпл')
    vsego.attrib['СтТовБезНДСВсего'] = f'{invoice.amount_untaxed:.2f}'
    vsego.attrib['СтТовУчНалВсего'] = f'{invoice.amount_total:.2f}'
    sumnal_vsego = ET.SubElement(vsego, 'СумНалВсего')
    sumnal_el = ET.SubElement(sumnal_vsego, 'СумНал')
    sumnal_el.text = f'{invoice.amount_tax:.2f}'

    # СвПродПер
    sv_prod_per = ET.SubElement(doc_el, 'СвПродПер')
    sv_per = ET.SubElement(sv_prod_per, 'СвПер')
    types = invoice.mapped('invoice_line_ids.product_id.type')
    if 'consu' in types and 'service' in types:
        transferred = 'Товары переданы, услуги оказаны'
    elif 'consu' in types:
        transferred = 'Товары переданы'
    else:
        transferred = 'Услуги оказаны'
    sv_per.attrib['СодОпер'] = transferred
    osn_per = ET.SubElement(sv_per, 'ОснПер')
    osn_per.attrib['НаимОсн'] = 'Без документа-основания'

    # Подписант
    podpisant = ET.SubElement(doc_el, 'Подписант')
    podpisant.attrib['ОснПолн'] = 'Должностные обязанности'
    podpisant.attrib['ОблПолн'] = '1'
    podpisant.attrib['Статус'] = '1'
    ul_el = ET.SubElement(podpisant, 'ЮЛ')
    ul_el.attrib['ИННЮЛ'] = QWebHelper.get_inn(invoice.company_id)
    chief = getattr(invoice.company_id, 'chief_id', False)
    chief_partner = chief.partner_id if chief else invoice.env.user.partner_id
    ul_el.attrib['Должн'] = chief_partner.function or ''
    fio = ET.SubElement(ul_el, 'ФИО')
    last_name, first_name, _middle = QWebHelper.get_fio(chief_partner)
    fio.attrib['Фамилия'] = last_name
    fio.attrib['Имя'] = first_name

    xml_bytes = ET.tostring(root, encoding='WINDOWS-1251', method='xml')
    return f'{idfile}.xml', xml_bytes, doc_guid
