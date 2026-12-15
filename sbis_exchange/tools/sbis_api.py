# -*- coding: utf-8 -*-
##############################################################################
#
#    ArtLineStudio Ltd.
#    Copyright (C) 2021-TODAY ArtLineStudio(<https://artlinespb.ru/>).
#    Author: George Yanguzov(<george@artlinespb.ru>)
#    License LGPL-3.0 or later (<http://www.gnu.org/licenses/lgpl>).
#
##############################################################################

import base64
import logging
import requests

from odoo import fields
from odoo.addons.l10n_ru_common.models.report_helper import QWebHelper

_logger = logging.getLogger(__name__)

TIMEOUT = 30

SBIS_ENDPOINTS = {
    'prod': {
        'auth': 'https://online.sbis.ru/auth/service/',
        'service': 'https://online.sbis.ru/service/?srv=1',
    },
    'test': {
        'auth': 'https://fix-online.sbis.ru/auth/service/',
        'service': 'https://fix-online.sbis.ru/service/?srv=1',
    },
}


class SbisApiError(Exception):
    """Exception raised when Saby (SBIS) JSON-RPC API returns an error."""


class SbisExchange:
    """JSON-RPC client for Saby (SBIS) EDI API."""

    def __init__(self, login, password, mode='test', account_number=None, user_agent='Odoo/19.0.0'):
        if mode not in SBIS_ENDPOINTS:
            raise ValueError(f"Unsupported Saby mode: {mode}")
        endpoints = SBIS_ENDPOINTS[mode]
        self.mode = mode
        self.url_auth = endpoints['auth']
        self.url_service = endpoints['service']
        self.headers = {
            'Content-Type': 'application/json-rpc;charset=utf-8',
            'Accept': '*/*',
            'User-Agent': user_agent,
        }
        auth_params = {
            'Логин': login,
            'Пароль': password,
        }
        if account_number:
            auth_params['НомерАккаунта'] = account_number

        rpc_input = {
            'jsonrpc': '2.0',
            'method': 'СБИС.Аутентифицировать',
            'params': {'Параметр': auth_params},
            'id': 0,
        }
        response_json = requests.post(
            url=self.url_auth, headers=self.headers, json=rpc_input, timeout=TIMEOUT
        ).json()
        self.check_response_json(response_json)
        self.headers['X-SBISSessionID'] = response_json.get('result')

    def check_response_json(self, response_json):
        if response_json.get('error'):
            error = response_json['error']
            if isinstance(error, dict):
                message = '\n'.join(f"{key}: {value}" for key, value in error.items())
            else:
                message = str(error)
            raise SbisApiError(message)

    def _build_participant(self, partner, cp_type=None):
        inn = QWebHelper.get_inn(partner)
        if not cp_type:
            if not partner.is_company:
                cp_type = 'individual'
            elif len(inn) == 12:
                cp_type = 'individual_entrepreneur'
            else:
                cp_type = 'organization'

        if cp_type == 'organization':
            return {
                'СвЮЛ': {
                    'ИНН': inn,
                    'КПП': QWebHelper.get_kpp(partner),
                    'Название': partner.name or '',
                }
            }
        if cp_type == 'individual_entrepreneur':
            last_name, first_name, _middle = QWebHelper.get_fio(partner)
            return {
                'СвФЛ': {
                    'ИНН': inn,
                    'Фамилия': last_name,
                    'Имя': first_name,
                }
            }
        return {
            'СвФЛ': {
                'ИНН': inn,
                'ЧастноеЛицо': 'Да',
            }
        }

    def counterparty_information(self, partner, cp_type='organization'):
        """https://saby.ru/help/integration/api/all_methods/companyinfo"""
        rpc_input = {
            'jsonrpc': '2.0',
            'method': 'СБИС.ИнформацияОКонтрагенте',
            'params': {'Участник': self._build_participant(partner, cp_type)},
            'id': 0,
        }
        response_json = requests.post(
            url=self.url_service, headers=self.headers, json=rpc_input, timeout=TIMEOUT
        ).json()
        self.check_response_json(response_json)
        return response_json.get('result') or {}

    def write_document(self, invoice, xml_bytes, filename, attachment_guid=None):
        """https://saby.ru/help/integration/api/all_methods/doc/"""
        partner = invoice.partner_id.commercial_partner_id
        partner_inn = QWebHelper.get_inn(partner)
        if len(partner_inn) == 10:
            counterparty = self._build_participant(partner, 'organization')
        elif len(partner_inn) == 12:
            counterparty = {'СвФЛ': {'ИНН': partner_inn}}
        else:
            raise SbisApiError(
                f"Partner INN length ({len(partner_inn)}) must be 10 (company) or 12 (individual entrepreneur)."
            )

        company_partner = invoice.company_id.partner_id
        company_inn = QWebHelper.get_inn(invoice.company_id)
        if len(company_inn) == 12:
            our_org = {'СвФЛ': {'ИНН': company_inn}}
        else:
            our_org = {
                'СвЮЛ': {
                    'ИНН': company_inn,
                    'КПП': QWebHelper.get_kpp(invoice.company_id),
                    'Название': invoice.company_id.name or company_partner.name or '',
                }
            }

        invoice_date = invoice.invoice_date or invoice.date or fields.Date.context_today(invoice)
        b64_data = base64.b64encode(xml_bytes).decode('ascii')
        attachment_payload = {
            'Файл': {
                'ДвоичныеДанные': b64_data,
                'Имя': filename,
            }
        }
        if attachment_guid:
            attachment_payload['Идентификатор'] = attachment_guid

        comment = getattr(invoice, 'comment', False) or invoice.narration or ''
        rpc_input = {
            'jsonrpc': '2.0',
            'method': 'СБИС.ЗаписатьДокумент',
            'params': {
                'Документ': {
                    'Вложение': [attachment_payload],
                    'Дата': invoice_date.strftime('%d.%m.%Y'),
                    'Номер': QWebHelper.numer(invoice.name) or invoice.name or '',
                    'Сумма': invoice.amount_total,
                    'Контрагент': counterparty,
                    'НашаОрганизация': our_org,
                    'Примечание': comment,
                    'Тип': 'ДокОтгрИсх',
                }
            },
            'id': 0,
        }
        response_json = requests.post(
            url=self.url_service, headers=self.headers, json=rpc_input, timeout=TIMEOUT
        ).json()
        self.check_response_json(response_json)
        return response_json.get('result') or {}

    def read_document(self, guid):
        """https://saby.ru/help/integration/api/all_methods/read_doc"""
        rpc_input = {
            'jsonrpc': '2.0',
            'method': 'СБИС.ПрочитатьДокумент',
            'params': {'Документ': {'Идентификатор': guid}},
            'id': 0,
        }
        response_json = requests.post(
            url=self.url_service, headers=self.headers, json=rpc_input, timeout=TIMEOUT
        ).json()
        self.check_response_json(response_json)
        return response_json.get('result') or {}

    def authexit(self):
        """https://saby.ru/help/integration/api/all_methods/authexit"""
        rpc_input = {
            'jsonrpc': '2.0',
            'method': 'СБИС.Выход',
            'params': {},
            'id': 0,
        }
        response_json = requests.post(
            url=self.url_auth, headers=self.headers, json=rpc_input, timeout=TIMEOUT
        ).json()
        self.check_response_json(response_json)
