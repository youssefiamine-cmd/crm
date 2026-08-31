# Part of the Commercial Jaltest project.
"""Deux commerciaux, un seul partenaire : le dossier ouvert de B doit arrêter
la conversion lancée par A.

L'invariant documenté dit qu'une conversion ne crée jamais de second dossier
tant qu'un dossier est ouvert. Les tests existants le vérifient en tant
qu'administrateur — or l'administrateur est membre du groupe Responsable
(commercial_security.xml:37), qui voit tout (commercial_deal_rule_all). Le
contrôle d'unicité passe donc toujours, et l'invariant paraît vrai.

Avec deux vrais utilisateurs du groupe Commercial, la règle personnelle
(commercial_deal_rule_personal) limite chacun à ses propres dossiers. Le
_read_group de action_convert_to_contact tourne dans l'environnement de A,
ne voit pas le dossier de B, conclut qu'aucun dossier n'est ouvert, et crée
le second.
"""

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestConversionAcrossSalespeople(TransactionCase):

    def setUp(self):
        super().setUp()
        group = self.env.ref('commercial_jaltest.group_commercial_user')

        # base.group_partner_manager est indispensable, et c'est une trouvaille
        # à part entière : group_commercial_user n'implique que base.group_user,
        # dont l'accès à res.partner est r=1 w=0 c=0 u=0. Sans ce second groupe,
        # action_convert_to_contact meurt en AccessError sur
        # res_partner.py:398 avant même d'arriver au contrôle d'unicité.
        # Le déploiement décrit dans HANDOVER n'attribue que les groupes Jaltest.
        partner_manager = self.env.ref('base.group_partner_manager')
        Users = self.env['res.users'].with_context(no_reset_password=True)

        # group_ids, et non groups_id : renommé en Odoo 19 (res_users.py:257).
        self.user_a = Users.create({
            'name': "Commercial A",
            'login': "commercial_a_jaltest",
            'group_ids': [(6, 0, [group.id, partner_manager.id])],
        })
        self.user_b = Users.create({
            'name': "Commercial B",
            'login': "commercial_b_jaltest",
            'group_ids': [(6, 0, [group.id, partner_manager.id])],
        })

        self.partner = self.env['res.partner'].create({
            'name': "Prospect Partagé",
            'commercial_stage': 'prospect',
            'prospect_status': 'interested',
        })

        # B tient déjà un dossier ouvert sur ce partenaire.
        self.deal_b = self.env['commercial.deal'].create({
            'partner_id': self.partner.id,
            'user_id': self.user_b.id,
            'state': 'contact',
        })

    def _open_deals(self):
        """Compté en sudo : on veut la vérité, pas la vue d'un utilisateur."""
        return self.env['commercial.deal'].sudo().search_count([
            ('partner_id', '=', self.partner.id),
            ('state', 'not in', ('done', 'cancel')),
        ])

    def test_b_deal_is_invisible_to_a(self):
        """Prémisse du bug : A ne voit pas le dossier de B."""
        visible = self.env['commercial.deal'].with_user(self.user_a).search_count([
            ('partner_id', '=', self.partner.id),
        ])
        self.assertEqual(
            visible, 0,
            "La règle personnelle est censée cacher le dossier de B à A ; si "
            "ce n'est plus le cas, la suite du raisonnement ne tient plus.")

    def test_a_cannot_open_a_second_deal_on_b_partner(self):
        """L'invariant : jamais deux dossiers ouverts sur le même partenaire."""
        self.assertEqual(self._open_deals(), 1, "Un seul dossier au départ.")

        self.partner.with_user(self.user_a).action_convert_to_contact()

        self.assertEqual(
            self._open_deals(), 1,
            "A a ouvert un second dossier sur un partenaire que B travaille "
            "déjà : _read_group tourne sous la règle personnelle et ne voit "
            "pas le dossier de B.")
