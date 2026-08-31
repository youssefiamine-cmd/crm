# Part of the Commercial Jaltest project.
"""Tout bouton d'une vue du module doit pointer sur une méthode qui existe.

Un bouton dont la méthode manque ne se voit pas au chargement : la vue s'affiche
normalement et l'erreur n'arrive qu'au clic, chez l'utilisateur. Ce test parcourt
donc toutes les vues du module et vérifie chaque bouton, plutôt que de se fier à
une relecture à l'œil.
"""

from lxml import etree

from odoo.tests import TransactionCase, tagged

MODULE = 'commercial_jaltest'


@tagged('post_install', '-at_install')
class TestViewButtonsResolve(TransactionCase):

    def _module_views(self):
        data = self.env['ir.model.data'].search([
            ('module', '=', MODULE), ('model', '=', 'ir.ui.view')])
        return self.env['ir.ui.view'].browse(data.mapped('res_id'))

    def _model_for(self, node, base_model):
        """Modèle auquel appartient un bouton, sous-vues comprises.

        Un bouton dans <field name="demo_ids"><list>…</list></field> appartient
        au comodèle de demo_ids, pas au modèle de la vue.
        """
        chain = []
        current = node.getparent()
        while current is not None:
            if current.tag == 'field' and current.get('name'):
                chain.append(current.get('name'))
            current = current.getparent()

        model = base_model
        for field_name in reversed(chain):
            field = self.env[model]._fields.get(field_name)
            if field is not None and field.comodel_name:
                model = field.comodel_name
        return model

    def test_every_object_button_has_its_method(self):
        missing = []
        checked = 0

        for view in self._module_views():
            root = etree.fromstring(view.arch)
            for button in root.iter('button'):
                name = button.get('name')
                if not name or button.get('type') != 'object':
                    continue
                model = self._model_for(button, view.model)
                checked += 1
                method = getattr(self.env[model], name, None)
                if not callable(method):
                    missing.append("%s.%s (vue %s)" % (model, name, view.name))

        self.assertTrue(checked, "Aucun bouton inspecté : le test ne teste rien.")
        self.assertFalse(missing, "Boutons sans méthode :\n  " + "\n  ".join(missing))

    def test_every_action_button_resolves(self):
        """Les boutons type=\"action\" doivent pointer sur une action existante."""
        missing = []
        for view in self._module_views():
            root = etree.fromstring(view.arch)
            for button in root.iter('button'):
                name = button.get('name')
                if not name or button.get('type') != 'action':
                    continue
                if not name.isdigit():
                    missing.append("%s : id non numérique (%s)" % (view.name, name))
                    continue
                action = self.env['ir.actions.actions'].browse(int(name)).exists()
                if not action:
                    missing.append("%s : action %s introuvable" % (view.name, name))
        self.assertFalse(missing, "Boutons d'action cassés :\n  " + "\n  ".join(missing))

    def test_returned_actions_are_renderable(self):
        """Un bouton peut résoudre sa méthode et casser quand même au clic.

        Les deux autres tests prouvent que la méthode existe, pas que ce
        qu'elle renvoie est affichable. Or une act_window rendue sous forme de
        dict n'a pas de clé « views » : d'ordinaire clean_action
        (web/controllers/utils.py:23-26) la complète depuis view_mode, mais
        seulement pour l'action de PREMIER niveau. Une act_window imbriquée
        sous params.next traverse call_button intacte, et _preprocessAction
        fait ensuite .map() sur undefined (action_service.js:442).

        Le piège est que la conversion, elle, a déjà été écrite : l'erreur
        n'arrive qu'après le commit, donc les données sont justes et l'écran
        est cassé.
        """
        partners = self.env['res.partner'].create([{
            'name': "Prospect Rendu %s" % i,
            'commercial_stage': 'prospect',
            'prospect_status': 'interested',
        } for i in range(2)])

        action = partners.action_convert_to_contact()
        self._assert_renderable(action, "action_convert_to_contact")

    def _assert_renderable(self, action, origin):
        """Toute act_window du dict, imbriquée comprise, doit porter « views »."""
        if not isinstance(action, dict):
            return
        if action.get('type') == 'ir.actions.act_window':
            views = action.get('views')
            self.assertTrue(
                views,
                "%s renvoie une act_window sans « views » : le client web "
                "fera .map() sur undefined." % origin,
            )
            for view in views:
                self.assertEqual(
                    len(view), 2,
                    "%s : chaque vue doit être un couple (id, type)." % origin)
                self.assertIsInstance(view[1], str)
        # params.next enchaîne une action derrière une notification.
        #
        # Libellé en ASCII pur : le handler console d'Odoo écrit en cp1252 sur
        # cette machine, et une flèche U+2192 dans un message d'échec fait
        # lever UnicodeEncodeError au logger — l'assertion échoue bien, mais le
        # rapport d'échec, lui, est illisible.
        nested = (action.get('params') or {}).get('next')
        if nested:
            self._assert_renderable(nested, "%s > params.next" % origin)

    def test_deal_views_offer_no_creation(self):
        """Un dossier ne naît que de la conversion : aucun bouton Nouveau.

        create="0" est lu par getActiveActions (web/views/utils.js:157-167) et
        ne fait que retirer le bouton — ir.model.access garde perm_create=1, le
        modèle reste créable par RPC. C'est un garde-fou d'écran, et il part
        sans bruit à la première édition distraite de l'arch : rien ne casse, le
        bouton revient simplement.

        Les trois vues comptent. Le kanban est dans le view_mode de l'action du
        menu (list,kanban,form) : il est à un clic de la liste et rendrait son
        propre bouton. En couvrir deux sur trois ne serait qu'un décor.
        """
        for xmlid, view_type in (
            ('commercial_jaltest.view_commercial_deal_list', 'list'),
            ('commercial_jaltest.view_commercial_deal_kanban', 'kanban'),
            ('commercial_jaltest.view_commercial_deal_form', 'form'),
        ):
            arch = etree.fromstring(self.env['commercial.deal'].get_view(
                self.env.ref(xmlid).id, view_type)['arch'])
            self.assertEqual(
                arch.get('create'), '0',
                "%s : create=\"0\" a disparu de l'arch, le bouton Nouveau est "
                "de retour." % xmlid)

    def test_the_partner_form_has_no_custom_header(self):
        """La fiche partenaire n'ajoute aucun en-tête à la vue standard.

        base.view_partner_form n'en a pas, et compileHeader
        (form_compiler.js:441) produit une barre visible même vide : en ajouter
        un poserait un bandeau gris sur toutes les fiches contact de la base.
        """
        arch = etree.fromstring(self.env['res.partner'].get_view(
            self.env.ref(
                'commercial_jaltest.view_partner_form_commercial_jaltest').id,
            'form')['arch'])
        self.assertFalse(arch.xpath('//header'),
                         "La fiche partenaire ne doit pas porter d'en-tête.")
