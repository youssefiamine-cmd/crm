# Part of the Commercial Jaltest project.
"""Le tampon d'entrée dans l'étape, l'ancienneté affichée et ses filtres.

state_since répond à « depuis combien de temps ce dossier n'a-t-il pas
bougé ? », ce que write_date ne sait pas faire : write_date date la dernière
écriture, quelle qu'elle soit. D'où le premier test — un write sans rapport ne
doit pas remettre le compteur à zéro.

Le dernier test est l'équivalent serveur d'un glisser-déposer sur le kanban :
dynamic_group_list.js:143-144 écrit simplement le champ de regroupement, donc
un drag est un write({'state': ...}) et rien d'autre. Les contraintes
documentaires restent le plancher, et la carte revient à sa colonne.
"""

from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from lxml import etree

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval


@tagged('post_install', '-at_install')
class TestStateSince(TransactionCase):

    def setUp(self):
        super().setUp()
        self.deal = self._deal("Garage Tampon")

    def _deal(self, name, state='contact', days_ago=None):
        """Un partenaire par dossier : un partenaire ne porte qu'un dossier ouvert."""
        partner = self.env['res.partner'].create({
            'name': name, 'is_company': True, 'commercial_stage': 'contact',
        })
        deal = self.env['commercial.deal'].create({
            'partner_id': partner.id, 'state': state,
        })
        if days_ago is not None:
            deal.state_since = fields.Datetime.now() - timedelta(days=days_ago)
        return deal

    # ------------------------------------------------------------------
    # Le tampon
    # ------------------------------------------------------------------
    def test_create_stamps_the_deal(self):
        self.assertTrue(self.deal.state_since,
                        "Un dossier naît dans un état : il doit être daté dès create().")

    def test_state_change_restamps(self):
        self.deal.state_since = fields.Datetime.now() - timedelta(days=40)
        before = self.deal.state_since
        self.deal.write({'state': 'demo'})
        self.assertGreater(self.deal.state_since, before,
                           "Changer d'étape redémarre le compteur.")

    def test_unrelated_write_does_not_restamp(self):
        self.deal.state_since = fields.Datetime.now() - timedelta(days=40)
        before = self.deal.state_since
        self.deal.write({'closing_note': "Relance téléphonique"})
        self.assertEqual(self.deal.state_since, before,
                         "C'est toute la raison d'être du champ : write_date, lui, "
                         "aurait bougé.")

    def test_writing_the_same_state_does_not_restamp(self):
        self.deal.state_since = fields.Datetime.now() - timedelta(days=40)
        before = self.deal.state_since
        self.deal.write({'state': self.deal.state})
        self.assertEqual(self.deal.state_since, before,
                         "Un glisser-déposer relâché dans sa propre colonne ne doit "
                         "pas effacer l'ancienneté.")

    def test_mixed_recordset_stamps_only_what_moved(self):
        """vals est commun au recordset : sans tri, l'immobile serait retamponné."""
        moving = self._deal("Garage Qui Bouge", state='contact', days_ago=40)
        still = self._deal("Garage Immobile", state='demo', days_ago=40)
        before_moving, before_still = moving.state_since, still.state_since

        (moving + still).write({'state': 'demo'})

        self.assertGreater(moving.state_since, before_moving)
        self.assertEqual(still.state_since, before_still,
                         "Ce dossier était déjà en démonstration : rien n'a bougé pour lui.")

    def test_explicit_value_passes_through(self):
        stamp = fields.Datetime.now() - timedelta(days=7)
        self.deal.write({'state': 'demo', 'state_since': stamp})
        self.assertEqual(self.deal.state_since, stamp,
                         "La reprise de données et les tests doivent pouvoir dater "
                         "un dossier eux-mêmes.")

    # ------------------------------------------------------------------
    # L'ancienneté affichée
    # ------------------------------------------------------------------
    def test_days_in_state_counts_whole_days(self):
        self.deal.state_since = fields.Datetime.now() - timedelta(days=20, hours=3)
        self.assertEqual(self.deal.days_in_state, 20)

    def test_days_in_state_is_zero_without_a_stamp(self):
        self.deal.state_since = False
        self.assertEqual(self.deal.days_in_state, 0,
                         "Une donnée manquante se lit « neuf », pas « en souffrance ».")

    def test_days_in_state_is_not_stored(self):
        self.assertFalse(self.env['commercial.deal']._fields['days_in_state'].store,
                         "Stocké, il serait juste le jour de son écriture et faux le "
                         "lendemain — d'où les filtres sur state_since.")

    # ------------------------------------------------------------------
    # Les filtres, lus dans l'arche et évalués comme le fait le client
    # ------------------------------------------------------------------
    def _filter_domain(self, filter_name):
        arch = etree.fromstring(
            self.env.ref('commercial_jaltest.view_commercial_deal_search').arch)
        node = arch.xpath("//filter[@name='%s']" % filter_name)
        self.assertTrue(node, "Filtre « %s » absent de la vue de recherche." % filter_name)
        return safe_eval(node[0].get('domain'),
                         {'context_today': lambda: date.today(),
                          'relativedelta': relativedelta})

    def test_stuck_filters_select_the_right_deals(self):
        fresh = self._deal("Garage Frais", days_ago=2)
        middle = self._deal("Garage Tiède", days_ago=20)
        old = self._deal("Garage Oublié", days_ago=40)
        mine = fresh + middle + old

        found_15 = self.env['commercial.deal'].search(
            self._filter_domain('filter_stuck_15') + [('id', 'in', mine.ids)])
        found_30 = self.env['commercial.deal'].search(
            self._filter_domain('filter_stuck_30') + [('id', 'in', mine.ids)])

        # Comparaison sur les ids en ensemble : _order trie par create_date
        # décroissante, l'ordre du search ne dit rien de ce qu'on vérifie ici.
        self.assertEqual(set(found_15.ids), set((middle + old).ids))
        self.assertEqual(set(found_30.ids), set(old.ids))

    def test_drag_backwards_is_allowed(self):
        """Décidé : corriger un mauvais glissement en remontant est voulu.

        _advance_to() interdit le retour en arrière, mais un drag ne passe pas
        par lui — il écrit le champ directement. Ce test épingle ce choix pour
        qu'un futur write() ne le referme pas sans qu'on s'en aperçoive.
        """
        self.deal.write({'state': 'demo'})
        self.deal.write({'state': 'contact'})
        self.assertEqual(self.deal.state, 'contact')
