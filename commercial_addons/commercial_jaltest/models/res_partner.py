# Part of the Commercial Jaltest project.

from datetime import datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# États fermés définis une seule fois, dans commercial_deal : la conversion et
# la contrainte d'unicité doivent parler des mêmes états, sans quoi ajouter un
# état fermé n'en corrigerait qu'une des deux.
from .commercial_deal import CLOSED_STATES

# Heure par défaut de la démonstration créée à la validation. Le commercial
# ajuste ensuite ; l'idée est seulement de ne pas la laisser sans date.
DEMO_DEFAULT_HOUR = 10
DEMO_DEFAULT_DURATION = 2.0

# Contenus que l'éditeur HTML laisse derrière lui quand le compte rendu est
# en réalité vide.
EMPTY_HTML = ('', '<p><br></p>', '<p><br/></p>', '<p></p>')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # ------------------------------------------------------------------
    # Classification commerciale
    # ------------------------------------------------------------------
    commercial_stage = fields.Selection(
        selection=[
            ('prospect', "Prospect"),
            ('contact', "Contact"),
            ('client', "Client"),
            ('lost', "Perdu"),
        ],
        string="Étape commerciale",
        # Volontairement sans default : un partenaire n'entre dans le pipeline
        # que si un commercial le classe explicitement. Avec un default, tous
        # les fournisseurs, contacts d'employés et la société elle-même se
        # retrouveraient dans le menu Prospects.
        index=True,
        tracking=True,
        help="Position du partenaire dans le pipeline commercial Jaltest. "
             "Vide tant que le partenaire n'a pas été qualifié.",
    )
    commercial_user_id = fields.Many2one(
        comodel_name='res.users',
        string="Commercial",
        default=lambda self: self.env.user,
        ondelete='set null',
        tracking=True,
        index=True,
    )

    # ------------------------------------------------------------------
    # Qualification du prospect (alimentée par l'import Excel)
    # ------------------------------------------------------------------
    contact_full_name = fields.Char(
        string="Nom complet",
        help="Nom de la personne à contacter chez ce prospect. Facultatif : "
             "beaucoup de lignes importées n'en portent pas.",
    )
    prospect_date = fields.Date(
        string="Date",
        help="Date à laquelle le prospect est entré.",
    )
    social_source = fields.Selection(
        selection=[
            ('facebook', "Facebook"),
            ('instagram', "Instagram"),
            ('linkedin', "LinkedIn"),
            ('tiktok', "TikTok"),
            ('whatsapp', "WhatsApp"),
            ('site_web', "Site web"),
            ('salon', "Salon"),
            ('telephone', "Téléphone"),
            ('autre', "Autre"),
        ],
        string="Type / Réseau social",
        index=True,
        help="Canal par lequel le prospect a été identifié.",
    )
    # Many2many et non Selection : une cellule « Intérêts » du fichier client
    # porte souvent plusieurs gammes (« JALTEST CV, JALTEST OHW »), et une
    # Selection ne peut structurellement en retenir qu'une.
    #
    # La table de relation est nommée explicitement pour que les scripts de
    # migration la connaissent avec certitude, au lieu de reproduire à la main
    # la règle de dérivation d'Odoo.
    jaltest_interest_ids = fields.Many2many(
        'jaltest.interest',
        relation='res_partner_jaltest_interest_rel',
        column1='partner_id', column2='interest_id',
        string="Intérêts",
    )
    prospect_status = fields.Selection(
        selection=[
            ('interested', "Intéressé"),
            ('not_interested', "Non intéressé"),
            ('pending', "À qualifier"),
        ],
        string="Statut",
        default='pending',
        index=True,
        tracking=True,
        help="Seuls les prospects « Intéressé » peuvent être passés en contact.",
    )
    import_batch = fields.Char(
        string="Lot d'import",
        index=True,
        copy=False,
        help="Nom du fichier et horodatage de l'import qui a créé cette fiche. "
             "Permet de retrouver — et d'annuler — un import raté.",
    )
    jaltest_needs = fields.Text(
        string="Besoins Jaltest",
        help="Besoins exprimés par le prospect, en texte libre.",
    )

    # ------------------------------------------------------------------
    # Démonstration
    # ------------------------------------------------------------------
    # Une seule case, et elle déclenche la planification. L'étape de
    # validation par un responsable a été retirée en 19.0.4.0.0 : elle
    # modélisait une approbation qui n'existe pas dans cette organisation, où
    # seul le commercial utilise le module. Le déclencheur a été déplacé sur
    # cette case-ci plutôt que supprimé — l'agenda continue de se remplir.
    demo_requested = fields.Boolean(
        string="Démonstration demandée",
        help="Le client demande une démonstration. Cocher cette case crée la "
             "démonstration et son événement d'agenda.",
    )

    # ------------------------------------------------------------------
    # Identifiants fiscaux & légaux
    # ------------------------------------------------------------------
    ice = fields.Char(string="ICE", help="Identifiant Commun de l'Entreprise")
    rc = fields.Char(string="RC", help="Registre de Commerce")
    if_fisc = fields.Char(string="IF", help="Identifiant Fiscal")

    # ------------------------------------------------------------------
    # Contact secondaire
    # ------------------------------------------------------------------
    secondary_contact_ids = fields.One2many(
        comodel_name='commercial.contact.secondaire',
        inverse_name='client_id',
        string="Contacts secondaires",
    )

    secondary_contact_id = fields.Many2one(
        comodel_name='res.partner',
        string="Contact secondaire",
        ondelete='set null',
        domain="['|', ('parent_id', '=', id), ('parent_id', '=', False)]",
    )
    secondary_contact_function = fields.Char(string="Fonction du contact secondaire")
    secondary_contact_phone = fields.Char(string="Téléphone du contact secondaire")
    secondary_contact_email = fields.Char(string="E-mail du contact secondaire")

    # ------------------------------------------------------------------
    # Démonstrations directes
    # ------------------------------------------------------------------
    partner_demo_ids = fields.One2many(
        comodel_name='commercial.demo',
        inverse_name='partner_id',
        string="Démonstrations",
    )

    # ------------------------------------------------------------------
    # Devis, bons de commande, factures
    # ------------------------------------------------------------------
    quotation_ids = fields.One2many(
        comodel_name='commercial.quotation',
        inverse_name='partner_id',
        string="Devis",
    )
    bon_commande_ids = fields.One2many(
        comodel_name='commercial.bon.commande',
        inverse_name='client_id',
        string="Bons de commande",
    )
    facture_ids = fields.One2many(
        comodel_name='commercial.facture',
        inverse_name='client_id',
        string="Factures",
    )

    # ------------------------------------------------------------------
    # Équipement Jaltest
    # ------------------------------------------------------------------
    equipment_ids = fields.One2many(
        comodel_name='jaltest.equipment',
        inverse_name='partner_id',
        string="Équipement",
    )
    # Stocké : la colonne de la liste doit pouvoir se trier et se filtrer, et
    # le compte ne dépend d'aucune date — contrairement à « expiré », qui
    # serait juste le jour de son écriture et faux le lendemain. C'est
    # pourquoi l'expiration reste un filtre de recherche et non un champ.
    equipment_count = fields.Integer(
        string="Nombre d'équipements",
        compute='_compute_equipment_count',
        store=True,
    )

    # ------------------------------------------------------------------
    # Relations ajoutées (Phase 2)
    # ------------------------------------------------------------------
    document_ids = fields.One2many(
        comodel_name='commercial.document',
        inverse_name='partner_id',
        string="Documents",
    )
    
    licence_ids = fields.One2many(
        comodel_name='jaltest.equipment.licence',
        inverse_name='partner_id',
        string="Licences",
    )
    
    support_case_ids = fields.One2many(
        comodel_name='commercial.support.case',
        inverse_name='partner_id',
        string="Cas de support",
    )
    
    open_support_case_count = fields.Integer(
        string="Cas de support ouverts",
        compute='_compute_support_case_metrics',
    )
    
    next_licence_expiry = fields.Date(
        string="Prochaine expiration de licence",
        compute='_compute_licence_metrics',
    )
    
    missing_required_documents = fields.Boolean(
        string="Documents requis manquants",
        compute='_compute_document_metrics',
    )

    # ------------------------------------------------------------------
    # Compteurs des boutons statistiques
    # ------------------------------------------------------------------
    commercial_demo_count = fields.Integer(
        string="Nombre de démonstrations", compute='_compute_commercial_counts')
    commercial_deal_ids = fields.One2many(
        comodel_name='commercial.deal',
        inverse_name='partner_id',
        string="Dossiers Commerciaux",
    )

    commercial_deal_count = fields.Integer(
        string="Nombre de dossiers", compute='_compute_commercial_counts')

    # ------------------------------------------------------------------
    # Calculs
    # ------------------------------------------------------------------
    @api.depends('equipment_ids')
    def _compute_equipment_count(self):
        # _read_group plutôt qu'une boucle : la liste des contacts affiche la
        # colonne sur toutes les lignes à la fois.
        counts = dict(self.env['jaltest.equipment']._read_group(
            [('partner_id', 'in', self.ids)], ['partner_id'], ['__count']))
        for partner in self:
            partner.equipment_count = counts.get(partner, 0)

    def _compute_commercial_counts(self):
        # _read_group : read_group est déprécié depuis Odoo 19.
        demo_data = dict(self.env['commercial.demo']._read_group(
            [('partner_id', 'in', self.ids)], ['partner_id'], ['__count'],
        ))
        deal_data = dict(self.env['commercial.deal']._read_group(
            [('partner_id', 'in', self.ids)], ['partner_id'], ['__count'],
        ))
        for partner in self:
            partner.commercial_demo_count = demo_data.get(partner, 0)
            partner.commercial_deal_count = deal_data.get(partner, 0)

    def _compute_support_case_metrics(self):
        for partner in self:
            partner.open_support_case_count = self.env['commercial.support.case'].search_count([
                ('partner_id', '=', partner.id),
                ('status', 'not in', ('resolved', 'closed'))
            ])

    def _compute_licence_metrics(self):
        for partner in self:
            licences = self.env['jaltest.equipment.licence'].search([
                ('partner_id', '=', partner.id),
                ('expiry_date', '!=', False)
            ], order='expiry_date asc', limit=1)
            partner.next_licence_expiry = licences.expiry_date if licences else False

    def _compute_document_metrics(self):
        for partner in self:
            # TODO: Implémenter la logique exacte des documents requis manquants
            partner.missing_required_documents = False

    # ------------------------------------------------------------------
    # Contraintes
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Surcharges ORM
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        partners = super().create(vals_list)
        requested = partners.filtered(lambda p: p.demo_requested)
        if requested:
            requested._schedule_requested_demo()
        return partners

    def write(self, vals):
        result = super().write(vals)
        # Le déclencheur est la case elle-même : la planification suit la
        # demande, sans étape d'approbation intermédiaire.
        if 'demo_requested' in vals:
            if vals['demo_requested']:
                self._schedule_requested_demo()
            else:
                self._drop_untouched_requested_demo()
        return result

    # ------------------------------------------------------------------
    # Démonstration validée -> agenda
    # ------------------------------------------------------------------
    def _next_working_day_start(self):
        """Prochain jour ouvré à 10 h, dans le fuseau de l'utilisateur.

        Renvoie un datetime naïf en UTC : c'est ce qu'attend un champ Datetime.
        Le samedi et le dimanche sont sautés ; « prochain » exclut aujourd'hui,
        une démonstration validée maintenant ne se planifie pas dans l'heure.
        """
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        local_now = pytz.utc.localize(fields.Datetime.now()).astimezone(tz)
        candidate = local_now.date() + timedelta(days=1)
        while candidate.weekday() >= 5:  # 5 = samedi, 6 = dimanche
            candidate += timedelta(days=1)
        # tz.localize et non replace(tzinfo=…) : seul le premier applique le
        # bon décalage, heure d'été comprise.
        local_start = tz.localize(datetime.combine(candidate, time(DEMO_DEFAULT_HOUR, 0)))
        return local_start.astimezone(pytz.utc).replace(tzinfo=None)

    def _one_line_address(self):
        """Adresse du partenaire ramenée sur une ligne, pour le champ Lieu."""
        self.ensure_one()
        if not self.contact_address:
            return False
        return ", ".join(
            part.strip() for part in self.contact_address.splitlines() if part.strip()
        )

    def _schedule_requested_demo(self):
        """Crée la démonstration et son événement d'agenda, une seule fois.

        Rien n'est créé si une démonstration est déjà ouverte (brouillon ou
        confirmée) pour ce client : cocher deux fois ne doit pas remplir
        l'agenda de doublons.

        Le drapeau jaltest_deal_demo_flow fait taire cette planification : le
        formulaire du dossier gère sa propre démonstration, avec les valeurs
        saisies et à l'enregistrement seulement. Les deux chemins divergent
        volontairement — voir CLAUDE.md.
        """
        if self.env.context.get('jaltest_deal_demo_flow'):
            return self.env['commercial.demo']

        Demo = self.env['commercial.demo']
        candidates = self.filtered(lambda p: p.demo_requested)
        if not candidates:
            return Demo

        # Une seule requête pour savoir qui a déjà une démonstration ouverte.
        open_rows = Demo._read_group(
            [('partner_id', 'in', candidates.ids),
             ('state', 'in', ('draft', 'confirmed'))],
            ['partner_id'], ['__count'],
        )
        already_open = {partner.id for partner, _count in open_rows}
        todo = candidates.filtered(lambda p: p.id not in already_open)
        if not todo:
            return Demo

        start = self._next_working_day_start()
        demos = Demo.create([{
            'partner_id': partner.id,
            'user_id': (partner.commercial_user_id or self.env.user).id,
            'company_id': partner.company_id.id or self.env.company.id,
            'date_start': start,
            'duration': DEMO_DEFAULT_DURATION,
            'location': partner._one_line_address(),
            'auto_created': True,
            'state': 'draft',
        } for partner in todo])

        # L'événement est créé tout de suite : la demande validée doit
        # apparaître dans Agenda sans attendre une confirmation.
        demos._sync_calendar_event()
        for demo in demos:
            demo.message_post(body=_(
                "Démonstration créée automatiquement à la demande du client, "
                "et ajoutée à l'agenda. Ajustez la date si besoin."))
        return demos

    def _drop_untouched_requested_demo(self):
        """Retire la démonstration créée automatiquement si rien n'a été fait.

        On ne supprime jamais une démonstration réalisée, confirmée, annotée,
        ou saisie à la main : décocher une case ne doit pas effacer un
        rendez-vous qui a eu lieu.

        Même garde que la planification : sous jaltest_deal_demo_flow, c'est le
        dossier qui supprime, et lui supprime aussi ce qui porte du travail —
        après confirmation explicite. Laisser tourner les deux ferait dépendre
        le résultat de l'ordre d'exécution.
        """
        if self.env.context.get('jaltest_deal_demo_flow'):
            return self.env['commercial.demo']

        demos = self.env['commercial.demo'].search([
            ('partner_id', 'in', self.ids),
            ('auto_created', '=', True),
            ('state', '=', 'draft'),
            ('result', '=', False),
        ])
        untouched = demos.filtered(
            lambda d: not d.notes or d.notes.strip() in EMPTY_HTML)
        if untouched:
            # unlink() retire aussi l'événement d'agenda, et supporte qu'il
            # ait déjà été supprimé à la main.
            untouched.unlink()
        return untouched

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def action_create_secondary_contact(self):
        """Ouvre un formulaire de contact pré-rempli rattaché au partenaire."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Nouveau contact secondaire"),
            'res_model': 'res.partner',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_parent_id': self.id,
                'default_type': 'contact',
                'default_company_id': self.company_id.id,
            },
        }

    def action_convert_to_contact(self):
        """Passe les prospects intéressés en contact, avec un dossier chacun.

        Trois règles :
          - seuls les prospects « Intéressé » sont convertis, les autres sont
            comptés et signalés plutôt que convertis en silence ;
          - un partenaire qui a déjà un dossier OUVERT n'en reçoit pas un
            second. Un dossier clôturé ou annulé n'empêche rien : un client
            qui renouvelle sa licence l'année suivante est une nouvelle vente ;
          - tout se fait en lots — aucune requête par ligne, pour que 200
            lignes cochées ne deviennent pas 200 recherches.
        """
        Deal = self.env['commercial.deal']

        interested = self.filtered(lambda p: p.prospect_status == 'interested')
        skipped_status = self - interested

        # Une seule requête pour savoir qui a déjà un dossier en cours.
        #
        # sudo(), en LECTURE seule, et c'est indispensable :
        # commercial_deal_rule_personal ne montre à un commercial que ses
        # propres dossiers. Sans sudo, ce contrôle ne voyait pas le dossier
        # ouvert d'un collègue et ouvrait un second dossier sur le même
        # partenaire — l'invariant « jamais deux dossiers ouverts » n'était
        # vrai que tant qu'un seul commercial travaillait, ou tant que tout
        # tournait en administrateur. Le sudo s'arrête à cette requête : la
        # création et l'écriture qui suivent restent sous les droits réels.
        open_rows = Deal.sudo()._read_group(
            [('partner_id', 'in', interested.ids),
             ('state', 'not in', CLOSED_STATES)],
            ['partner_id'], ['__count'],
        )
        with_open_deal = {partner.id for partner, _count in open_rows}

        to_convert = interested.filtered(lambda p: p.id not in with_open_deal)
        skipped_open = interested - to_convert

        deals = Deal.create([{
            'partner_id': partner.id,
            'user_id': self.env.user.id,
            'company_id': partner.company_id.id or self.env.company.id,
            'state': 'contact',
        } for partner in to_convert])

        # Un client déjà signé n'est pas rétrogradé : « client » dit qu'il a
        # déjà acheté, l'état du dossier dit où en est la vente en cours.
        # Sans ce filtre, un renouvellement effaçait la qualité de client.
        newly_contacted = to_convert.filtered(lambda p: p.commercial_stage != 'client')
        if newly_contacted:
            newly_contacted.write({'commercial_stage': 'contact'})

        return self._notify_conversion(deals, skipped_status, skipped_open)

    def _notify_conversion(self, deals, skipped_status, skipped_open):
        """Message de compte rendu, puis ouverture de la liste des contacts."""
        if not deals and not skipped_open:
            raise UserError(_(
                "Aucun prospect converti.\n\n"
                "%(total)s fiche(s) sélectionnée(s), dont %(skipped)s qui ne sont "
                "pas au statut « Intéressé ».\n"
                "Corrigez le statut dans la liste, puis relancez l'action.",
                total=len(self), skipped=len(skipped_status),
            ))

        details = []
        if skipped_status:
            details.append(_(
                "%s ignoré(s) : statut différent de « Intéressé »", len(skipped_status)))
        if skipped_open:
            details.append(_(
                "%s ignoré(s) : un dossier est déjà ouvert", len(skipped_open)))

        message = _("%s contact(s) créé(s).", len(deals))
        if details:
            message = "%s %s." % (message, " ; ".join(details))

        # Les dossiers déjà ouverts sont montrés eux aussi : la sélection
        # aboutit sur l'ensemble du travail en cours, pas sur une liste vide.
        #
        # Cette recherche reste volontairement SANS sudo, à l'inverse du
        # contrôle d'unicité plus haut. Le dossier déjà ouvert peut appartenir
        # à un collègue : le compte rendu dit qu'il en existe un, il ne dit pas
        # à qui, et l'écran ne doit pas le montrer davantage.
        target_deals = deals
        if not target_deals:
            target_deals = self.env['commercial.deal'].search([
                ('partner_id', 'in', skipped_open.ids),
                ('state', 'not in', CLOSED_STATES),
            ])

        params = {
            'title': _("Passage en contact"),
            'message': message,
            'type': 'success' if deals else 'warning',
            'sticky': bool(details),
        }
        # On n'enchaîne que s'il y a réellement quelque chose à afficher.
        # target_deals peut être vide alors que le message annonce un dossier
        # déjà ouvert : celui d'un collègue, filtré par la règle personnelle.
        # Enchaîner quand même posait une liste vide juste après avoir dit
        # qu'un dossier existait — le pire des deux mondes. Sans « next »,
        # l'utilisateur garde sa liste de prospects et lit le compte rendu.
        if target_deals:
            # displayNotificationAction retourne params.next
            # (web/.../client_actions.js:23) : on affiche le compte rendu
            # ET on enchaîne sur la liste.
            #
            # « views » est obligatoire ici, et c'est un piège : d'habitude
            # un dict d'act_window s'en passe, parce que clean_action
            # (web/controllers/utils.py:23-26) appelle generate_views pour
            # le compléter à partir de view_mode. Mais clean_action ne
            # regarde QUE l'action de premier niveau — ici une
            # ir.actions.client — et ne descend jamais dans params. Cette
            # act_window imbriquée traverse donc call_button intacte, puis
            # _executeClientAction la repasse à doAction
            # (action_service.js:1318-1320) où _preprocessAction fait
            # action.views.map() (action_service.js:442) : sans la clé,
            # TypeError côté navigateur — après que la conversion a été
            # écrite et committée.
            params['next'] = {
                'type': 'ir.actions.act_window',
                'name': _("Contacts"),
                'res_model': 'commercial.deal',
                'view_mode': 'list,form',
                'views': [(False, 'list'), (False, 'form')],
                'domain': [('id', 'in', target_deals.ids)],
                'target': 'current',
            }

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': params,
        }

    def action_view_commercial_demos(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Démonstrations"),
            'res_model': 'commercial.demo',
            'view_mode': 'list,form,calendar',
            'domain': [('partner_id', '=', self.id)],
            'context': {
                'default_partner_id': self.id,
                'default_user_id': self.commercial_user_id.id or self.env.user.id,
            },
        }

    def action_view_commercial_deals(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Dossiers commerciaux"),
            'res_model': 'commercial.deal',
            'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)],
            'context': {
                'default_partner_id': self.id,
                'default_user_id': self.commercial_user_id.id or self.env.user.id,
            },
        }
