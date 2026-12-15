# -*- coding: utf-8 -*-
import re


class QWebHelper:
    """Helper utilities for Russian document numbering, addresses, and requisites."""

    @staticmethod
    def numer(name):
        if name:
            numeration = re.findall(r'\d+$', name)
            if numeration:
                return numeration[0]
        return ''

    @staticmethod
    def address(partner):
        parts = []
        if partner.zip:
            parts.append(partner.zip)
        if partner.city:
            parts.append(partner.city)
        if partner.street:
            parts.append(partner.street)
        if partner.street2:
            parts.append(partner.street2)
        return ', '.join(parts)

    @staticmethod
    def get_inn(record):
        """Return INN from `inn` field if set, else from `vat`."""
        inn = getattr(record, 'inn', False)
        if inn:
            return inn.strip()
        vat = getattr(record, 'vat', False)
        if vat:
            vat = vat.strip()
            if vat.upper().startswith('RU'):
                vat = vat[2:].strip()
            return vat
        return ''

    @staticmethod
    def get_kpp(record):
        """Return KPP from `kpp` field if set."""
        return (getattr(record, 'kpp', False) or '').strip()

    @staticmethod
    def get_egrul(partner):
        """Return EGRUL address if set."""
        return (getattr(partner, 'egrul', False) or '').strip()

    @staticmethod
    def get_fio(partner):
        """Return (lastname, firstname, patronymic) from fields or partner.name."""
        lastname = getattr(partner, 'lastname', False) or ''
        firstname = getattr(partner, 'firstname', False) or ''
        middlename = getattr(partner, 'middlename', False) or ''
        if lastname or firstname:
            return lastname, firstname, middlename
        name_parts = (partner.name or '').split()
        if name_parts and name_parts[0].lower() == 'ип':
            name_parts = name_parts[1:]
        last, first, middle = (name_parts + ['', '', ''])[:3]
        return last, first, middle
