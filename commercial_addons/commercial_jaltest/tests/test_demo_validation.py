# Part of the Commercial Jaltest project.
"""Une démonstration demandée doit apparaître dans l'agenda.

Le déclencheur était `demo_validated`, une étape d'approbation qui modélisait
un circuit inexistant dans cette organisation. Il est passé sur
`demo_requested` en `19.0.4.0.0` : la planification, son garde-fou anti-doublon
et le retrait prudent à la décoche sont inchangés — seule la case qui les
déclenche a changé. Ces tests sont donc les mêmes, repointés.
"""

from datetime import datetime, timedelta

import pytz

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestRequestedDemoGoesToAgenda(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Demo = self.env['commercial.demo']
        # Créée SANS la demande : c'est la cocher qui doit planifier, et
        # plusieurs tests vérifient d'abord qu'il n'y a rien.
        self.partner = self.env['res.partner'].create({
            'name': "Client Demo Agenda",
            'commercial_stage': 'prospect',
            'prospect_status': 'interested',
            'street': "12 rue des Essais",
            'city': "Casablanca",
        })

    def _demos(self):
        return self.Demo.search([('partner_id', '=', self.partner.id)])

    # ------------------------------------------------------------------
    # Création à la demande
    # ------------------------------------------------------------------
    def test_request_creates_demo_and_event(self):
        self.assertFalse(self._demos(), "Aucune démonstration avant la demande.")

        self.partner.demo_requested = True

        demo = self._demos()
        self.assertEqual(len(demo), 1, "La demande doit créer une démonstration.")
        self.assertTrue(demo.auto_created)
        self.assertEqual(demo.state, 'draft')
        self.assertTrue(demo.calendar_event_id,
                        "L'événement d'agenda doit exister immédiatement.")
        self.assertTrue(demo.calendar_event_id.exists())
        # Le lieu est repris de l'adresse du client.
        self.assertIn("Casablanca", demo.location or '')

    def test_default_date_is_next_working_day_at_ten(self):
        self.partner.demo_requested = True
        demo = self._demos()

        tz = pytz.timezone(self.env.user.tz or 'UTC')
        local = pytz.utc.localize(demo.date_start).astimezone(tz)

        self.assertEqual(local.hour, 10, "10 h dans le fuseau de l'utilisateur.")
        self.assertEqual(local.minute, 0)
        self.assertLess(local.weekday(), 5, "Jamais un samedi ni un dimanche.")

        today_local = pytz.utc.localize(datetime.utcnow()).astimezone(tz).date()
        self.assertGreater(local.date(), today_local,
                           "« Prochain » jour ouvré : jamais aujourd'hui.")

        # L'événement d'agenda porte la même date que la démonstration.
        self.assertEqual(demo.calendar_event_id.start, demo.date_start)

    def test_second_request_creates_no_duplicate(self):
        self.partner.demo_requested = True
        first = self._demos()
        # Elle est confirmée : la décoche la laisse en place, donc une nouvelle
        # demande retrouve une démonstration déjà ouverte.
        first.action_confirm()
        self.partner.demo_requested = False
        self.partner.demo_requested = True

        self.assertEqual(self._demos(), first,
                         "Demander deux fois ne doit pas remplir l'agenda de doublons.")

    def test_existing_open_demo_blocks_creation(self):
        manual = self.Demo.create({
            'partner_id': self.partner.id,
            'date_start': datetime.now() + timedelta(days=3),
        })
        self.partner.demo_requested = True
        demos = self._demos()
        self.assertEqual(len(demos), 1, "La démonstration déjà ouverte suffit.")
        self.assertEqual(demos, manual)
        self.assertFalse(manual.auto_created)

    # ------------------------------------------------------------------
    # Retrait à la décoche — sans jamais effacer du travail réel
    # ------------------------------------------------------------------
    def test_unrequesting_removes_untouched_demo_and_event(self):
        self.partner.demo_requested = True
        demo = self._demos()
        event = demo.calendar_event_id
        self.assertTrue(event.exists())

        self.partner.demo_requested = False

        self.assertFalse(self._demos(), "Une démonstration intacte est retirée.")
        self.assertFalse(event.exists(), "Son événement d'agenda part avec elle.")

    def test_unrequesting_keeps_a_demo_that_happened(self):
        self.partner.demo_requested = True
        demo = self._demos()
        demo.action_confirm()
        demo.action_done()

        self.partner.demo_requested = False

        self.assertTrue(demo.exists(),
                        "Une démonstration réalisée ne doit jamais être effacée.")
        self.assertEqual(demo.state, 'done')

    def test_unrequesting_keeps_a_demo_with_a_report(self):
        self.partner.demo_requested = True
        demo = self._demos()
        demo.notes = "<p>Le client veut une licence CV.</p>"

        self.partner.demo_requested = False

        self.assertTrue(demo.exists(),
                        "Un compte rendu saisi rend la démonstration intouchable.")

    def test_unrequesting_keeps_a_confirmed_demo(self):
        self.partner.demo_requested = True
        demo = self._demos()
        demo.action_confirm()

        self.partner.demo_requested = False

        self.assertTrue(demo.exists(), "Une démonstration confirmée est conservée.")

    def test_unrequesting_keeps_a_manual_demo(self):
        manual = self.Demo.create({
            'partner_id': self.partner.id,
            'date_start': datetime.now() + timedelta(days=2),
        })
        self.partner.demo_requested = True
        self.partner.demo_requested = False
        self.assertTrue(manual.exists(),
                        "Une démonstration saisie à la main n'est jamais retirée.")

    def test_adjusting_the_date_still_allows_removal(self):
        # Le commercial est censé ajuster la date : cela ne doit pas figer
        # la démonstration.
        self.partner.demo_requested = True
        demo = self._demos()
        demo.date_start = datetime.now() + timedelta(days=9)
        self.assertEqual(demo.calendar_event_id.start, demo.date_start,
                         "L'agenda suit la nouvelle date.")

        self.partner.demo_requested = False
        self.assertFalse(self._demos())

    # ------------------------------------------------------------------
    # Résilience : l'événement supprimé à la main
    # ------------------------------------------------------------------
    def test_deleting_the_event_by_hand_does_not_crash(self):
        self.partner.demo_requested = True
        demo = self._demos()
        demo.calendar_event_id.unlink()
        demo.invalidate_recordset()

        self.assertFalse(demo.calendar_event_id,
                         "ondelete='set null' vide la référence.")
        # Aucune de ces opérations ne doit lever.
        demo.action_confirm()
        self.assertTrue(demo.calendar_event_id, "L'événement est recréé.")
        demo.calendar_event_id.unlink()
        demo.invalidate_recordset()
        self.partner.demo_requested = False
        self.assertTrue(demo.exists(), "Confirmée : elle survit à la décoche.")

    # ------------------------------------------------------------------
    # La règle existante reste
    # ------------------------------------------------------------------
    def test_converting_a_client_does_not_demote_them(self):
        """Un renouvellement crée un dossier sans effacer la qualité de client."""
        client = self.env['res.partner'].create({
            'name': "Client fidèle",
            'commercial_stage': 'client',
            'prospect_status': 'interested',
        })
        client.action_convert_to_contact()

        self.assertEqual(client.commercial_stage, 'client',
                         "Un client qui renouvelle reste un client.")
        self.assertEqual(
            self.env['commercial.deal'].search_count([('partner_id', '=', client.id)]), 1,
            "Le renouvellement crée bien son dossier.")

    def test_request_on_create(self):
        created = self.env['res.partner'].create({
            'name': "Demandé dès la création",
            'commercial_stage': 'prospect',
            'demo_requested': True,
        })
        demo = self.Demo.search([('partner_id', '=', created.id)])
        self.assertEqual(len(demo), 1,
                         "Une fiche créée avec la demande doit aussi produire sa démo.")
        self.assertTrue(demo.calendar_event_id)
