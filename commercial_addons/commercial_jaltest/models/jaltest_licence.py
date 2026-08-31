# Part of the Commercial Jaltest project.

from odoo import api, fields, models
from datetime import timedelta

class JaltestLicenceRule(models.Model):
    _name = 'jaltest.licence.rule'
    _description = "Règle de renouvellement de licence"
    _order = 'sequence, name'

    name = fields.Char(string="Nom de la règle", required=True)
    sequence = fields.Integer(string="Séquence", default=10)
    duration_months = fields.Integer(string="Durée (mois)", required=True, default=12)
    active = fields.Boolean(string="Active", default=True)

    remind_90_days = fields.Boolean(string="Rappel 90 jours", default=False)
    remind_60_days = fields.Boolean(string="Rappel 60 jours", default=False)
    remind_30_days = fields.Boolean(string="Rappel 30 jours", default=True)
    remind_7_days = fields.Boolean(string="Rappel 7 jours", default=True)
    remind_0_days = fields.Boolean(string="Rappel jour d'expiration", default=True)


class JaltestLicenceType(models.Model):
    _name = 'jaltest.licence.type'
    _description = "Type de licence (Catalogue)"
    _order = 'name'

    name = fields.Char(string="Nom de la licence", required=True)
    code = fields.Char(string="Code / Référence", required=True)
    rule_id = fields.Many2one(
        comodel_name='jaltest.licence.rule',
        string="Règle par défaut",
    )
    active = fields.Boolean(string="Actif", default=True)


class JaltestEquipmentLicence(models.Model):
    _name = 'jaltest.equipment.licence'
    _description = "Licence Jaltest sur équipement"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'expiry_date desc'

    name = fields.Char(string="Licence", related='type_id.name', store=True)
    
    type_id = fields.Many2one(
        comodel_name='jaltest.licence.type',
        string="Type de licence",
        required=True,
        tracking=True,
    )
    
    equipment_id = fields.Many2one(
        comodel_name='jaltest.equipment',
        string="Équipement",
        required=True,
        ondelete='cascade',
        tracking=True,
    )
    
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        related='equipment_id.partner_id',
        string="Client",
        store=True,
        index=True,
    )

    activation_date = fields.Date(string="Date d'activation", tracking=True)
    expiry_date = fields.Date(string="Date d'expiration", tracking=True)
    
    rule_id = fields.Many2one(
        comodel_name='jaltest.licence.rule',
        string="Règle de renouvellement appliquée",
        tracking=True,
    )
    
    status = fields.Selection(
        selection=[
            ('active', "Active"),
            ('expiring_soon', "Expire bientôt"),
            ('expired', "Expirée"),
            ('renewal_pending', "En attente de renouvellement"),
            ('renewed', "Renouvelée"),
            ('cancelled', "Annulée"),
        ],
        string="Statut",
        compute='_compute_status',
        store=True,
        tracking=True,
    )
    
    account_identifier = fields.Char(string="Identifiant de compte (ex: KB)", tracking=True)
    
    kb_setup_status = fields.Selection(
        selection=[
            ('not_required', "Non requis"),
            ('form_required', "Formulaire requis"),
            ('form_received', "Formulaire reçu"),
            ('account_pending', "Création en attente"),
            ('account_created', "Compte créé"),
            ('setup_pending', "Configuration en attente"),
            ('configured', "Configuré"),
            ('blocked', "Bloqué"),
        ],
        string="Statut KB Diagnostics",
        default='not_required',
        tracking=True,
    )
    
    notes = fields.Text(string="Notes")

    reminder_90_sent = fields.Boolean(string="Rappel 90j envoyé", default=False, tracking=True)
    reminder_60_sent = fields.Boolean(string="Rappel 60j envoyé", default=False, tracking=True)
    reminder_30_sent = fields.Boolean(string="Rappel 30j envoyé", default=False, tracking=True)
    reminder_7_sent = fields.Boolean(string="Rappel 7j envoyé", default=False, tracking=True)
    reminder_0_sent = fields.Boolean(string="Rappel 0j envoyé", default=False, tracking=True)

    @api.depends('expiry_date', 'activation_date')
    def _compute_status(self):
        today = fields.Date.context_today(self)
        for licence in self:
            # Pour l'instant, un statut simplifié. Les cron mettront à jour ce champ si nécessaire.
            if not licence.expiry_date:
                licence.status = 'active'
                continue
            
            if licence.status in ('renewed', 'cancelled', 'renewal_pending'):
                # Ces statuts sont forcés manuellement ou par une action spécifique
                continue

            days_to_expiry = (licence.expiry_date - today).days
            if days_to_expiry < 0:
                licence.status = 'expired'
            elif days_to_expiry <= 30:
                licence.status = 'expiring_soon'
            else:
                licence.status = 'active'

    @api.model
    def _cron_check_renewals(self):
        """Cron idempotent pour la gestion des rappels de renouvellement."""
        today = fields.Date.context_today(self)
        Log = self.env['jaltest.licence.reminder.log']
        
        # We process all active licences that have an expiry date and an associated rule
        licences = self.search([
            ('expiry_date', '!=', False),
            ('type_id.rule_id', '!=', False),
            ('status', 'in', ['active', 'expired'])
        ])

        for licence in licences:
            rule = licence.type_id.rule_id
            if not rule.active:
                continue

            days_remaining = (licence.expiry_date - today).days
            threshold_to_trigger = None

            if days_remaining <= 0 and rule.remind_0_days:
                threshold_to_trigger = 0
            elif days_remaining <= 7 and rule.remind_7_days:
                threshold_to_trigger = 7
            elif days_remaining <= 30 and rule.remind_30_days:
                threshold_to_trigger = 30
            elif days_remaining <= 60 and rule.remind_60_days:
                threshold_to_trigger = 60
            elif days_remaining <= 90 and rule.remind_90_days:
                threshold_to_trigger = 90

            if threshold_to_trigger is not None:
                existing_log = Log.search([
                    ('licence_id', '=', licence.id),
                    ('expiry_date', '=', licence.expiry_date),
                    ('threshold', '=', threshold_to_trigger)
                ], limit=1)

                if not existing_log:
                    Log.create({
                        'licence_id': licence.id,
                        'expiry_date': licence.expiry_date,
                        'threshold': threshold_to_trigger,
                    })

                    user_id = licence.partner_id.commercial_user_id or self.env.user
                    summary = "Renouvellement de licence"
                    if threshold_to_trigger == 0:
                        summary = "Licence Expirée - Renouvellement urgent"
                    else:
                        summary = f"Rappel de renouvellement (J-{threshold_to_trigger})"
                        
                    licence.activity_schedule(
                        'mail.mail_activity_data_todo',
                        user_id=user_id.id,
                        summary=summary,
                        note=f"La licence {licence.name} pour l'équipement {licence.equipment_id.serial_number} (Client {licence.partner_id.name}) expire le {licence.expiry_date}.",
                        date_deadline=today,
                    )

    def write(self, vals):
        # Tracking history
        for licence in self:
            if 'expiry_date' in vals and vals['expiry_date'] != licence.expiry_date:
                self.env['jaltest.licence.history'].create({
                    'licence_id': licence.id,
                    'old_expiry_date': licence.expiry_date,
                    'new_expiry_date': vals['expiry_date'],
                    'rule_id': vals.get('rule_id', licence.rule_id.id),
                    'user_id': self.env.uid,
                })
        return super().write(vals)

class JaltestLicenceHistory(models.Model):
    _name = 'jaltest.licence.history'
    _description = "Historique des renouvellements de licence"
    _order = 'create_date desc'

    licence_id = fields.Many2one('jaltest.equipment.licence', string="Licence", required=True, ondelete='cascade')
    old_expiry_date = fields.Date(string="Ancienne date d'expiration")
    new_expiry_date = fields.Date(string="Nouvelle date d'expiration", required=True)
    rule_id = fields.Many2one('jaltest.licence.rule', string="Règle appliquée")
    user_id = fields.Many2one('res.users', string="Renouvelé par", required=True)
    create_date = fields.Datetime(string="Date de renouvellement", readonly=True)

class JaltestLicenceReminderLog(models.Model):
    _name = 'jaltest.licence.reminder.log'
    _description = "Historique des rappels de renouvellement"
    
    licence_id = fields.Many2one('jaltest.equipment.licence', string="Licence", required=True, ondelete='cascade')
    expiry_date = fields.Date(string="Date d'expiration ciblée", required=True)
    threshold = fields.Integer(string="Palier de rappel (jours)", required=True)
    date_sent = fields.Datetime(string="Date d'envoi", default=fields.Datetime.now, required=True)

    _sql_constraints = [
        ('unique_reminder', 'unique(licence_id, expiry_date, threshold)', 'Un seul rappel par palier et date d\'expiration.')
    ]
