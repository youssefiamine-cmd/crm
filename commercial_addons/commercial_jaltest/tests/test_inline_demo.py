# Part of the Commercial Jaltest project.
"""La démonstration « en cours » vue depuis le dossier, et ses propositions.

Ce fichier épingle la définition de current_demo_id, parce qu'elle est un
choix et non une évidence : la prochaine à venir l'emporte sur une passée, et
une démonstration annulée ou réalisée n'est jamais en cours — sans quoi une
démonstration terminée resterait modifiable depuis le formulaire du dossier.

Les cinq champs saisissables ne sont ni stockés ni related : ils reflètent la
démonstration quand elle existe, et proposent des valeurs quand elle n'existe
pas encore. Le second cas est ce qui interdisait un related — un related n'a
rien à écrire tant que la cible n'existe pas.
"""

from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestInlineDemo(TransactionCase):

    def setUp(self):
        super().setUp()
        self.deal = self._deal("Garage Démo")

    def _deal(self, name):
        """Un partenaire par dossier : un partenaire ne porte qu'un dossier ouvert."""
        partner = self.env['res.partner'].create({
            'name': name,
            'is_company': True,
            'commercial_stage': 'contact',
            'street': "12 rue des Ateliers",
            'city': "Casablanca",
        })
        return self.env['commercial.deal'].create({
            'partner_id': partner.id, 'state': 'contact',
        })

    def _demo(self, deal, days, state='draft'):
        """Une démonstration décalée de `days` jours par rapport à maintenant."""
        return self.env['commercial.demo'].create({
            'partner_id': deal.partner_id.id,
            'deal_id': deal.id,
            'date_start': fields.Datetime.now() + timedelta(days=days),
            'state': state,
        })

    # ------------------------------------------------------------------
    # Quelle démonstration est « en cours »
    # ------------------------------------------------------------------
    def test_upcoming_wins_over_past(self):
        past = self._demo(self.deal, -10)
        upcoming = self._demo(self.deal, +3)
        self.assertEqual(self.deal.current_demo_id, upcoming,
                         "À venir l'emporte sur passée, même plus récente.")
        self.assertNotEqual(self.deal.current_demo_id, past)

    def test_the_soonest_upcoming_wins(self):
        self._demo(self.deal, +20)
        soonest = self._demo(self.deal, +2)
        self.assertEqual(self.deal.current_demo_id, soonest)

    def test_falls_back_to_the_most_recent_past(self):
        self._demo(self.deal, -30)
        recent = self._demo(self.deal, -2)
        self.assertEqual(self.deal.current_demo_id, recent,
                         "Sans démonstration à venir, la dernière passée.")

    def test_cancelled_is_never_current(self):
        self._demo(self.deal, +3, state='cancel')
        self.assertFalse(self.deal.current_demo_id,
                         "Une démonstration annulée n'est pas la démonstration en cours.")

    def test_done_is_never_current(self):
        self._demo(self.deal, +3, state='done')
        self.assertFalse(self.deal.current_demo_id,
                         "Une démonstration réalisée appartient à l'historique.")

    def test_confirmed_can_be_current(self):
        confirmed = self._demo(self.deal, +3, state='confirmed')
        self.assertEqual(self.deal.current_demo_id, confirmed)

    def test_no_demo_at_all_leaves_it_empty(self):
        self.assertFalse(self.deal.current_demo_id)

    # ------------------------------------------------------------------
    # Les cinq champs : reflet, ou proposition
    # ------------------------------------------------------------------
    def test_fields_mirror_the_current_demo(self):
        demo = self._demo(self.deal, +3)
        demo.write({'location': "Chez le client", 'duration': 3.5})
        self.assertEqual(self.deal.demo_date_start, demo.date_start)
        self.assertEqual(self.deal.demo_duration, 3.5)
        self.assertEqual(self.deal.demo_location, "Chez le client")

    def test_proposals_when_there_is_no_demo(self):
        """Le formulaire propose sans rien écrire : aucune démonstration ne naît ici."""
        before = self.env['commercial.demo'].search_count([])

        proposed = self.deal.demo_date_start
        self.assertTrue(proposed, "Une date doit être proposée.")
        self.assertGreater(proposed, fields.Datetime.now(),
                           "Le prochain jour ouvré est dans le futur.")
        self.assertEqual(proposed.hour, 10, "10 h, comme la fiche client.")
        self.assertLess(proposed.weekday(), 5, "Jamais un samedi ni un dimanche.")
        self.assertEqual(self.deal.demo_duration, 2.0)
        self.assertIn("Casablanca", self.deal.demo_location or '',
                      "Le lieu proposé reprend l'adresse du client.")
        self.assertFalse(self.deal.demo_notes)

        self.assertEqual(self.env['commercial.demo'].search_count([]), before,
                         "Lire les propositions ne doit créer aucune démonstration.")

    def test_writing_a_field_updates_the_current_demo(self):
        demo = self._demo(self.deal, +3)
        self.deal.demo_location = "Atelier Nord"
        self.assertEqual(demo.location, "Atelier Nord",
                         "L'inverse partagé écrit sur la démonstration en cours.")

    def test_writing_without_a_demo_creates_nothing(self):
        """L'étape (ii) créera ; à ce stade, écrire sans cible ne doit pas planter."""
        before = self.env['commercial.demo'].search_count([])
        self.deal.demo_location = "Nulle part"
        self.assertEqual(self.env['commercial.demo'].search_count([]), before)

    # ------------------------------------------------------------------
    # L'historique
    # ------------------------------------------------------------------
    def test_previous_excludes_the_current_one(self):
        past = self._demo(self.deal, -10)
        upcoming = self._demo(self.deal, +3)
        self.assertEqual(self.deal.current_demo_id, upcoming)
        self.assertEqual(self.deal.previous_demo_ids, past)
        self.assertEqual(self.deal.previous_demo_count, 1)

    def test_previous_is_empty_with_a_single_demo(self):
        self._demo(self.deal, +3)
        self.assertFalse(self.deal.previous_demo_ids)
        self.assertEqual(self.deal.previous_demo_count, 0)

    def test_previous_holds_done_and_cancelled(self):
        done = self._demo(self.deal, -5, state='done')
        cancelled = self._demo(self.deal, -4, state='cancel')
        self.assertFalse(self.deal.current_demo_id)
        self.assertEqual(self.deal.previous_demo_ids, done + cancelled)
        self.assertEqual(self.deal.previous_demo_count, 2)

    # ------------------------------------------------------------------
    # Création et suppression à l'enregistrement (étape ii)
    # ------------------------------------------------------------------
    def test_switching_on_creates_one_demo_and_one_event(self):
        before = self.env['commercial.demo'].search_count([])
        self.deal.write({'demo_requested': True})

        self.assertEqual(self.env['commercial.demo'].search_count([]), before + 1,
                         "Exactement une démonstration, pas deux.")
        demo = self.deal.current_demo_id
        self.assertTrue(demo)
        self.assertEqual(demo.deal_id, self.deal)
        self.assertTrue(demo.calendar_event_id,
                        "L'agenda suit dès l'enregistrement.")
        self.assertFalse(demo.auto_created,
                         "Créée depuis le dossier : la fiche client ne doit pas "
                         "pouvoir la supprimer en silence.")

    def test_switching_on_uses_the_values_typed_in_the_form(self):
        when = fields.Datetime.now() + timedelta(days=5)
        self.deal.write({
            'demo_requested': True,
            'demo_date_start': when,
            'demo_location': "Chez le client, Rabat",
            'demo_duration': 4.0,
        })
        demo = self.deal.current_demo_id
        self.assertEqual(demo.date_start, when)
        self.assertEqual(demo.location, "Chez le client, Rabat")
        self.assertEqual(demo.duration, 4.0)

    def test_the_address_lands_even_though_the_form_no_longer_shows_it(self):
        """Lieu n'est plus sur l'écran : la valeur doit venir du calcul.

        _create_demo_from_form lit vals.get('demo_location', deal.demo_location).
        Le formulaire n'envoie plus la clé, donc c'est la proposition calculée —
        l'adresse du client — qui est reprise. Sans ce repli, retirer le champ de
        l'arche créerait des démonstrations sans lieu, en silence.
        """
        self.deal.write({'demo_requested': True})
        self.assertIn("Casablanca", self.deal.current_demo_id.location or '')

    def test_switching_on_twice_creates_nothing_more(self):
        self.deal.write({'demo_requested': True})
        first = self.deal.current_demo_id
        self.deal.write({'demo_requested': True})
        self.assertEqual(self.deal.current_demo_id, first,
                         "Le garde-fou anti-doublon tient aussi côté dossier.")

    def test_creating_a_deal_with_the_switch_on_creates_the_demo(self):
        partner = self.env['res.partner'].create({
            'name': "Garage À La Création", 'is_company': True,
            'commercial_stage': 'contact'})
        deal = self.env['commercial.deal'].create({
            'partner_id': partner.id, 'state': 'contact',
            'demo_requested': True,
        })
        self.assertTrue(deal.current_demo_id)
        self.assertTrue(deal.current_demo_id.calendar_event_id)

    def test_switching_off_deletes_a_clean_demo_and_its_event(self):
        self.deal.write({'demo_requested': True})
        demo = self.deal.current_demo_id
        event = demo.calendar_event_id
        self.assertTrue(event)

        self.deal.write({'demo_requested': False})

        self.assertFalse(demo.exists(), "La démonstration est supprimée.")
        self.assertFalse(event.exists(), "Son événement d'agenda aussi.")
        self.assertFalse(self.deal.current_demo_id)

    def test_switching_off_is_refused_when_there_is_a_report(self):
        self.deal.write({'demo_requested': True})
        demo = self.deal.current_demo_id
        demo.notes = "<p>Le client a demandé un devis.</p>"

        with self.assertRaises(UserError):
            self.deal.write({'demo_requested': False})
        self.assertTrue(demo.exists(), "Rien ne doit être supprimé.")

    def test_switching_off_is_refused_when_there_is_a_result(self):
        self.deal.write({'demo_requested': True})
        demo = self.deal.current_demo_id
        demo.result = 'interested'

        with self.assertRaises(UserError):
            self.deal.write({'demo_requested': False})
        self.assertTrue(demo.exists())

    def test_an_empty_html_report_does_not_block_deletion(self):
        """« Vide » pour l'éditeur HTML, c'est <p><br></p>, pas ''."""
        self.deal.write({'demo_requested': True})
        demo = self.deal.current_demo_id
        demo.notes = "<p><br></p>"
        self.deal.write({'demo_requested': False})
        self.assertFalse(demo.exists())

    # ------------------------------------------------------------------
    # Le chemin partenaire n'a pas bougé
    # ------------------------------------------------------------------
    def test_the_partner_path_still_creates_immediately(self):
        """Cocher sur la fiche client crée tout de suite, comme avant."""
        partner = self.env['res.partner'].create({
            'name': "Garage Fiche Client", 'is_company': True,
            'commercial_stage': 'prospect'})
        partner.demo_requested = True

        demo = self.env['commercial.demo'].search([('partner_id', '=', partner.id)])
        self.assertEqual(len(demo), 1)
        self.assertTrue(demo.auto_created,
                        "Le chemin partenaire crée toujours une démo auto.")
        self.assertTrue(demo.calendar_event_id)

    def test_the_partner_path_still_drops_only_untouched_demos(self):
        partner = self.env['res.partner'].create({
            'name': "Garage Fiche Client 2", 'is_company': True,
            'commercial_stage': 'prospect'})
        partner.demo_requested = True
        demo = self.env['commercial.demo'].search([('partner_id', '=', partner.id)])
        demo.notes = "<p>Compte rendu saisi</p>"

        partner.demo_requested = False

        self.assertTrue(demo.exists(),
                        "Le chemin partenaire ne supprime jamais du travail saisi, "
                        "et il ne lève pas d'erreur non plus.")

    # ------------------------------------------------------------------
    # L'interrupteur appartient au dossier, et l'étape le suit (19.0.8.0.0)
    # ------------------------------------------------------------------
    def test_the_switch_is_the_deals_own(self):
        """Plus un reflet de la fiche client : les deux ne se parlent plus."""
        self.assertFalse(self.deal.partner_id.demo_requested)
        self.deal.write({'demo_requested': True})
        self.assertTrue(self.deal.demo_requested)
        self.assertFalse(
            self.deal.partner_id.demo_requested,
            "Écrire sur le dossier ne doit plus toucher la fiche client.")

        self.deal.partner_id.demo_requested = False
        self.assertTrue(
            self.deal.demo_requested,
            "Et la fiche client ne doit plus commander le dossier.")

    def test_the_column_follows_the_deals_switch(self):
        self.assertEqual(self.deal.demo_requested_label, "Non")
        self.deal.write({'demo_requested': True})
        self.assertEqual(self.deal.demo_requested_label, "Oui")

    def test_the_column_still_reads_oui_after_the_demo_is_done(self):
        self.deal.write({'demo_requested': True})
        self.deal.current_demo_id.action_done()
        self.assertEqual(
            self.deal.demo_requested_label, "Oui",
            "La colonne lit l'interrupteur, pas l'état des démonstrations.")

    def test_the_column_still_reads_oui_after_the_demo_is_cancelled(self):
        self.deal.write({'demo_requested': True})
        self.deal.current_demo_id.action_cancel()
        self.assertEqual(self.deal.demo_requested_label, "Oui")

    def test_creating_the_demo_moves_contact_to_demo_and_stamps(self):
        self.assertEqual(self.deal.state, 'contact')
        # Vieilli d'abord : fields.Datetime.now() est tronqué à la seconde, donc
        # deux tampons pris dans la même seconde sont égaux et ne prouveraient
        # rien. Même technique que test_state_since.py.
        before = fields.Datetime.now() - timedelta(days=1)
        self.deal.state_since = before

        self.deal.write({'demo_requested': True})

        self.assertEqual(self.deal.state, 'demo')
        self.assertGreater(self.deal.state_since, before,
                           "Un changement d'étape horodate, ici comme ailleurs.")

    def test_a_deal_already_at_quotation_does_not_move(self):
        self.deal.write({'state': 'quotation'})
        stamp = self.deal.state_since
        self.deal.write({'demo_requested': True})
        self.assertEqual(self.deal.state, 'quotation',
                         "Un dossier plus avancé ne revient pas à Démonstration.")
        self.assertEqual(self.deal.state_since, stamp)

    def test_unticking_never_moves_the_state_backwards(self):
        self.deal.write({'demo_requested': True})
        self.assertEqual(self.deal.state, 'demo')
        stamp = self.deal.state_since
        self.deal.write({'demo_requested': False})
        self.assertEqual(self.deal.state, 'demo',
                         "Décocher supprime la démonstration, pas l'étape.")
        self.assertEqual(self.deal.state_since, stamp)

    def test_the_skip_button_shows_only_off_and_at_contact(self):
        """Le modificateur est lu dans l'arche, pas reproduit à la main."""
        from lxml import etree
        from odoo.tools.safe_eval import safe_eval
        arch = etree.fromstring(self.env['commercial.deal'].get_view(
            self.env.ref('commercial_jaltest.view_commercial_deal_form').id,
            'form')['arch'])
        node = arch.xpath(
            "//button[@name='action_skip_demo_to_quotation']")[0]
        holder = node.getparent()
        expr = holder.get('invisible') or node.get('invisible')
        self.assertTrue(expr, "Le bouton doit porter une condition d'affichage.")

        def hidden(demo_requested, state):
            return bool(safe_eval(
                expr, {'demo_requested': demo_requested, 'state': state}))

        self.assertFalse(hidden(False, 'contact'), "Visible : éteint et à Contact.")
        self.assertTrue(hidden(True, 'contact'), "Caché : interrupteur allumé.")
        self.assertTrue(hidden(False, 'demo'), "Caché : déjà en démonstration.")
        self.assertTrue(hidden(False, 'quotation'), "Caché : déjà au devis.")

    def test_the_skip_button_moves_to_quotation_and_stamps(self):
        before = fields.Datetime.now() - timedelta(days=1)
        self.deal.state_since = before
        self.deal.action_skip_demo_to_quotation()
        self.assertEqual(self.deal.state, 'quotation')
        self.assertGreater(self.deal.state_since, before)

    def test_the_skip_button_refuses_when_the_switch_is_on(self):
        self.deal.write({'demo_requested': True})
        with self.assertRaises(UserError):
            self.deal.action_skip_demo_to_quotation()

    def test_none_of_the_new_fields_is_stored(self):
        """Non stockés, donc aucune colonne et aucune donnée à reprendre."""
        model = self.env['commercial.deal']
        for name in ('current_demo_id', 'demo_date_start', 'demo_duration',
                     'demo_location', 'demo_contact_id', 'demo_notes',
                     'previous_demo_ids', 'previous_demo_count'):
            self.assertFalse(model._fields[name].store, name)
