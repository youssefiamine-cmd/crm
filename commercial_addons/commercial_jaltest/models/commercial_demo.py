# Part of the Commercial Jaltest project.

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class CommercialDemo(models.Model):
    _name = 'commercial.demo'
    _description = "Démonstration Jaltest"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_start desc, id desc'
    _rec_name = 'name'

    name = fields.Char(
        string="Référence",
        required=True,
        readonly=True,
        copy=False,
        default=lambda self: _("Nouveau"),
        index='trigram',
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string="Client / Prospect",
        required=True,
        ondelete='cascade',
        tracking=True,
        index=True,
    )
    contact_id = fields.Many2one(
        comodel_name='res.partner',
        string="Personne rencontrée",
        ondelete='set null',
        domain="['|', ('parent_id', '=', partner_id), ('id', '=', partner_id)]",
    )
    user_id = fields.Many2one(
        comodel_name='res.users',
        string="Commercial",
        default=lambda self: self.env.user,
        ondelete='set null',
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string="Société",
        required=True,
        ondelete='cascade',
        default=lambda self: self.env.company,
        index=True,
    )

    date_start = fields.Datetime(
        string="Date et heure de début",
        required=True,
        default=lambda self: fields.Datetime.now(),
        tracking=True,
    )
    date_stop = fields.Datetime(
        string="Date et heure de fin",
        compute='_compute_date_stop',
        store=True,
        readonly=False,
        tracking=True,
    )
    duration = fields.Float(
        string="Durée (heures)",
        default=2.0,
        compute='_compute_duration',
        store=True,
        readonly=False,
    )
    location = fields.Char(string="Lieu")

    state = fields.Selection(
        selection=[
            ('draft', "Brouillon"),
            ('confirmed', "Confirmée"),
            ('done', "Réalisée"),
            ('cancel', "Annulée"),
        ],
        string="État",
        default='draft',
        required=True,
        tracking=True,
        copy=False,
        index=True,
    )
    result = fields.Selection(
        selection=[
            ('interested', "Intéressé"),
            ('to_follow_up', "À relancer"),
            ('not_interested', "Non intéressé"),
        ],
        string="Résultat",
        tracking=True,
        copy=False,
    )
    notes = fields.Html(string="Compte rendu")

    deal_id = fields.Many2one(
        comodel_name='commercial.deal',
        string="Dossier commercial",
        ondelete='set null',
        index=True,
    )
    calendar_event_id = fields.Many2one(
        comodel_name='calendar.event',
        string="Événement agenda",
        # set null : supprimer l'événement dans l'agenda ne doit JAMAIS
        # supprimer la démonstration.
        ondelete='set null',
        copy=False,
        readonly=True,
    )
    auto_created = fields.Boolean(
        string="Créée automatiquement",
        default=False,
        copy=False,
        readonly=True,
        help="Créée par la validation d'une démonstration sur la fiche client. "
             "Sert à savoir ce qui peut être retiré si la validation est annulée : "
             "on ne retire jamais une démonstration saisie à la main.",
    )

    # ------------------------------------------------------------------
    # Calculs
    # ------------------------------------------------------------------
    @api.depends('date_start', 'duration')
    def _compute_date_stop(self):
        """date_stop et duration dépendent l'un de l'autre.

        Même technique que calendar.event._compute_stop : on retire duration
        de la file de recalcul pour ne pas déclencher une boucle en lisant
        demo.duration ci-dessous.
        """
        duration_field = self._fields['duration']
        self.env.remove_to_compute(duration_field, self)
        for demo in self:
            if demo.date_start:
                demo.date_stop = demo.date_start + timedelta(
                    minutes=round((demo.duration or 2.0) * 60))
            else:
                demo.date_stop = False

    @api.depends('date_start', 'date_stop')
    def _compute_duration(self):
        for demo in self:
            if demo.date_start and demo.date_stop:
                delta = demo.date_stop - demo.date_start
                demo.duration = round(delta.total_seconds() / 3600.0, 2)
            else:
                demo.duration = demo.duration or 2.0

    # ------------------------------------------------------------------
    # Contraintes
    # ------------------------------------------------------------------
    @api.constrains('date_start', 'date_stop')
    def _check_dates(self):
        for demo in self:
            if demo.date_start and demo.date_stop and demo.date_stop < demo.date_start:
                raise ValidationError(_(
                    "La date de fin de la démonstration « %s » ne peut pas être "
                    "antérieure à sa date de début.", demo.display_name,
                ))

    @api.constrains('duration')
    def _check_duration(self):
        for demo in self:
            if demo.duration < 0:
                raise ValidationError(_("La durée d'une démonstration ne peut pas être négative."))

    # ------------------------------------------------------------------
    # Onchange
    # ------------------------------------------------------------------
    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            if self.contact_id and self.contact_id.commercial_partner_id != self.partner_id.commercial_partner_id:
                self.contact_id = False
            if not self.location:
                self.location = self.partner_id._one_line_address()
            if self.partner_id.commercial_user_id:
                self.user_id = self.partner_id.commercial_user_id

    # ------------------------------------------------------------------
    # Synchronisation agenda
    # ------------------------------------------------------------------
    def _get_live_calendar_event(self):
        """Retourne l'événement lié s'il existe encore réellement en base.

        L'utilisateur peut avoir supprimé l'événement depuis l'application
        Agenda : ondelete='set null' vide alors le champ, mais on double la
        sécurité avec exists() pour les cas de cache/transaction.
        """
        self.ensure_one()
        return self.calendar_event_id.sudo().exists()

    def _prepare_calendar_event_values(self):
        self.ensure_one()
        attendees = self.user_id.partner_id | self.partner_id | self.contact_id
        return {
            'name': _("Démonstration Jaltest : %s", self.partner_id.display_name),
            'start': self.date_start,
            'stop': self.date_stop or self.date_start,
            'duration': self.duration,
            'allday': False,
            'location': self.location or False,
            'description': self.notes or False,
            'user_id': self.user_id.id or self.env.user.id,
            'partner_ids': [fields.Command.set(attendees.ids)],
            'res_model_id': self.env['ir.model']._get_id('commercial.demo'),
            'res_id': self.id,
        }

    def _sync_calendar_event(self):
        """Crée l'événement s'il manque, le met à jour s'il existe encore."""
        for demo in self:
            if demo.state == 'cancel':
                continue
            event = demo._get_live_calendar_event()
            values = demo._prepare_calendar_event_values()
            if event:
                event.write(values)
            else:
                new_event = self.env['calendar.event'].sudo().with_context(
                    # Évite les mails d'invitation automatiques à chaque resync.
                    mail_create_nolog=True,
                    mail_notrack=True,
                ).create(values)
                demo.calendar_event_id = new_event.id

    def _remove_calendar_event(self):
        for demo in self:
            event = demo._get_live_calendar_event()
            if event:
                event.unlink()
            demo.calendar_event_id = False

    # ------------------------------------------------------------------
    # Surcharges ORM
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') or vals['name'] == _("Nouveau"):
                vals['name'] = self.env['ir.sequence'].with_company(
                    vals.get('company_id') or self.env.company.id
                ).next_by_code('commercial_jaltest.demo') or _("Nouveau")
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        # Toute modification de la planification est répercutée sur l'agenda.
        synced_fields = {'date_start', 'date_stop', 'duration', 'location',
                         'partner_id', 'contact_id', 'user_id', 'notes'}
        if synced_fields & vals.keys():
            # Une démonstration encore en brouillon mais qui porte déjà un
            # événement (cas de la validation depuis la fiche client) doit
            # elle aussi suivre : sinon l'agenda garderait l'ancienne date.
            self.filtered(
                lambda d: d.state in ('confirmed', 'done')
                or (d.state == 'draft' and d.calendar_event_id)
            )._sync_calendar_event()
        return res

    def unlink(self):
        self._remove_calendar_event()
        return super().unlink()

    def copy_data(self, default=None):
        default = dict(default or {})
        vals_list = super().copy_data(default=default)
        for vals in vals_list:
            vals.setdefault('name', _("Nouveau"))
        return vals_list

    # ------------------------------------------------------------------
    # Boutons de la barre d'état
    # ------------------------------------------------------------------
    def action_confirm(self):
        for demo in self:
            if demo.state != 'draft':
                raise UserError(_(
                    "Seule une démonstration en brouillon peut être confirmée (« %s »).",
                    demo.display_name,
                ))
        self.write({'state': 'confirmed'})
        self._sync_calendar_event()
        return True

    def action_done(self):
        for demo in self:
            if demo.state not in ('confirmed', 'draft'):
                raise UserError(_(
                    "La démonstration « %s » ne peut pas être marquée comme réalisée "
                    "depuis son état actuel.", demo.display_name,
                ))
        self.write({'state': 'done'})
        return True

    def action_cancel(self):
        self.write({'state': 'cancel'})
        self._remove_calendar_event()
        return True

    def action_draft(self):
        self.write({'state': 'draft', 'result': False})
        self._remove_calendar_event()
        return True

    def action_view_calendar_event(self):
        self.ensure_one()
        event = self._get_live_calendar_event()
        if not event:
            raise UserError(_(
                "L'événement agenda de cette démonstration n'existe plus. "
                "Confirmez à nouveau la démonstration pour le recréer."
            ))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Événement agenda"),
            'res_model': 'calendar.event',
            'res_id': event.id,
            'view_mode': 'form',
        }
