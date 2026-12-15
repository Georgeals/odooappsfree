# -*- coding: utf-8 -*-
from odoo import models


class AccountMoveSendWizard(models.TransientModel):
    _inherit = 'account.move.send.wizard'

    def _compute_sending_method_checkboxes(self):
        super()._compute_sending_method_checkboxes()
        for wizard in self:
            checkboxes = wizard.sending_method_checkboxes
            if checkboxes and 'saby' in checkboxes and wizard.company_id.sbis_edi_mode == 'test':
                checkboxes = dict(checkboxes)
                saby_box = dict(checkboxes['saby'])
                saby_box['label'] = f"{saby_box['label']} (Test)"
                checkboxes['saby'] = saby_box
                wizard.sending_method_checkboxes = checkboxes
