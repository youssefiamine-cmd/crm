# Part of the Commercial Jaltest project.
"""Vérifications du formulaire à six onglets.

Le test navigateur est là pour une raison précise : le widget pdf_viewer avait
été confirmé « présent dans le bundle » sans jamais avoir été vu à l'écran.
Présent dans le bundle et rendu dans la page sont deux choses différentes.
"""

import base64

from odoo.tests import HttpCase, tagged

# Le plus petit PDF valide qui s'ouvre réellement dans PDF.js.
MINIMAL_PDF = base64.b64encode(b"""%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R\
/Resources<</Font<</F1 5 0 R>>>>>>endobj
4 0 obj<</Length 62>>stream
BT /F1 18 Tf 20 100 Td (Devis Jaltest de test) Tj ET
endstream
endobj
5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj
trailer<</Root 1 0 R>>
""")


@tagged('post_install', '-at_install')
class TestDealFormTabs(HttpCase):

    def setUp(self):
        super().setUp()
        self.partner = self.env['res.partner'].create({
            'name': "Client Test PDF",
            'commercial_stage': 'contact',
            'prospect_status': 'interested',
        })
        self.deal = self.env['commercial.deal'].create({
            'partner_id': self.partner.id,
            'state': 'contact',
            'quotation_pdf': MINIMAL_PDF,
            'quotation_pdf_name': "devis_test.pdf",
        })

    # ------------------------------------------------------------------
    # Structure : l'ordre des onglets est celui du cahier des charges
    # ------------------------------------------------------------------
    def test_tab_order_and_content(self):
        from lxml import etree
        arch = etree.fromstring(
            self.env['commercial.deal'].get_view(
                self.env.ref('commercial_jaltest.view_commercial_deal_form').id,
                'form')['arch'])

        # Plus d'onglets depuis 19.0.9.0.0 : six sections, chacune liée à son
        # étape. L'ordre reste celui du parcours, et chaque condition est
        # vérifiée mot pour mot — une section qui s'affiche à la mauvaise étape
        # est invisible à l'œil tant qu'on n'ouvre pas un dossier dans cet état.
        self.assertFalse(
            arch.xpath('//notebook'),
            "Le notebook a été retiré : les sections le remplacent.",
        )

        # Un div nommé ET porteur d'une condition : c'est la définition d'une
        # section. Sans le @invisible, le xpath ramasse aussi oe_button_box.
        sections = arch.xpath('//sheet/div[@name and @invisible]')
        self.assertEqual(
            [div.get('name') for div in sections],
            ['deal_jaltest', 'deal_demo', 'deal_quotation',
             'deal_signed_quotation', 'deal_invoice', 'deal_closing'],
            "L'ordre des six sections ne doit pas changer : c'est l'écran de travail.",
        )
        self.assertEqual(
            [div.get('invisible') for div in sections],
            ["state not in ('contact', 'prospect', 'cancel')",
             "state != 'demo'",
             "state != 'quotation'",
             "state != 'signed'",
             "state != 'invoiced'",
             "state != 'done'"],
            "Chaque section n'apparaît qu'à son étape ; « Information client » "
            "couvre aussi prospect et cancel, sinon ces deux états ne montrent rien.",
        )

        # Les clés citées ci-dessus doivent exister sur le champ, sans quoi la
        # condition serait toujours vraie et la section jamais visible.
        keys = dict(self.env['commercial.deal']._fields['state'].selection)
        for key in ('prospect', 'contact', 'demo', 'quotation', 'signed',
                    'invoiced', 'done', 'cancel'):
            self.assertIn(key, keys)
        self.assertEqual(keys['signed'], "Bon de commande")

        # « Annuler » a dû sortir des sections : il se cache à done et à cancel,
        # or Clôture ne s'affiche qu'à done — dedans, il serait inatteignable.
        cancel = arch.xpath("//button[@name='action_cancel']")
        self.assertEqual(len(cancel), 1)
        self.assertFalse(
            cancel[0].xpath("ancestor::div[@name='deal_closing']"),
            "Le bouton Annuler ne doit pas être enfermé dans la section Clôture.",
        )
        self.assertEqual(cancel[0].get('invisible'), "state in ('done', 'cancel')")

        # La section Information client : l'ordre des groupes suit la saisie, et
        # la demande de création de compte se lit juste après les besoins.
        jaltest_page = arch.xpath("//div[@name='deal_jaltest']")[0]
        self.assertEqual(
            [group.get('string') for group in jaltest_page.xpath('./group')],
            ["Besoins Jaltest", "Demande de création de compte client",
             "Équipement", "Contact secondaire"],
            "L'ordre des groupes de l'onglet Information client a changé.",
        )
        request = jaltest_page.xpath(".//field[@name='account_request_file']")[0]
        self.assertEqual(
            request.get('filename'), 'account_request_filename',
            "Sans filename=, le widget binaire ne sait pas nommer le fichier.",
        )

        # Les trois sections documentaires sont en téléversement seul.
        for page_name, field, filename in (
            ('deal_quotation', 'quotation_pdf', 'quotation_pdf_name'),
            ('deal_signed_quotation', 'signed_quotation_pdf', 'signed_quotation_pdf_name'),
            ('deal_invoice', 'invoice_pdf', 'invoice_pdf_name'),
        ):
            page = arch.xpath("//div[@name='%s']" % page_name)[0]
            node = page.xpath(".//field[@name='%s']" % field)[0]
            self.assertEqual(node.get('widget'), 'pdf_viewer')
            self.assertEqual(node.get('filename'), filename)
            self.assertFalse(
                page.xpath(".//button"),
                "La section %s ne doit porter aucun bouton : téléversement seul." % page_name,
            )

        # invoice_number est bien un Char saisi à la main.
        self.assertEqual(self.env['commercial.deal']._fields['invoice_number'].type, 'char')
        self.assertTrue(arch.xpath("//div[@name='deal_invoice']//field[@name='invoice_number']"))

        # Aucune trace de comptabilité ni de vente.
        for banned in ('amount_total', 'sale_order_id', 'invoice_id', 'currency_id'):
            self.assertFalse(
                arch.xpath("//field[@name='%s']" % banned),
                "Le champ %s ne doit plus figurer sur le formulaire." % banned,
            )

    # ------------------------------------------------------------------
    # Ce que le lecteur PDF va réellement chercher
    #
    # Sans navigateur, on peut déjà prouver les deux choses qui cassent
    # l'affichage : le flux binaire servi par /web/content, et la présence
    # de la visionneuse PDF.js chargée dans l'iframe.
    # ------------------------------------------------------------------
    def test_pdf_stream_and_viewer_asset(self):
        import os
        from odoo.modules.module import get_module_path

        for field, filename_field in (
            ('quotation_pdf', 'quotation_pdf_name'),
            ('signed_quotation_pdf', 'signed_quotation_pdf_name'),
            ('invoice_pdf', 'invoice_pdf_name'),
        ):
            self.deal.write({field: MINIMAL_PDF, filename_field: "doc.pdf"})

            # On lit la pièce jointe elle-même plutôt que ir.binary :
            # _get_stream_from finit sur request.db et n'est utilisable que
            # dans un vrai cycle HTTP.
            attachment = self.env['ir.attachment'].sudo().search([
                ('res_model', '=', 'commercial.deal'),
                ('res_id', '=', self.deal.id),
                ('res_field', '=', field),
            ], limit=1)
            self.assertTrue(attachment,
                            "Aucune pièce jointe créée pour %s" % field)
            self.assertEqual(attachment.mimetype, 'application/pdf',
                             "%s doit être servi en application/pdf" % field)
            self.assertTrue(attachment.raw.startswith(b'%PDF-'),
                            "%s ne commence pas par l'en-tête PDF" % field)
            self.assertGreater(len(attachment.raw), 100)

        # L'iframe pointe sur la visionneuse PDF.js : si ce fichier manque,
        # l'iframe reste blanche sans la moindre erreur serveur.
        viewer = os.path.join(
            get_module_path('web'), 'static', 'lib', 'pdfjs', 'web', 'viewer.html')
        self.assertTrue(os.path.exists(viewer),
                        "La visionneuse PDF.js est absente : %s" % viewer)

    # ------------------------------------------------------------------
    # Le lecteur PDF s'affiche-t-il vraiment dans le navigateur ?
    #
    # Ce test est ignoré tant que websocket-client n'est pas installé :
    # Odoo pilote Chrome par le protocole DevTools, qui passe par un
    # websocket. Le voir « sauté » n'est pas le voir « réussi ».
    # ------------------------------------------------------------------
    def test_pdf_viewer_renders_in_browser(self):
        action = self.env.ref('commercial_jaltest.action_commercial_deal_list')
        url = "/odoo/action-%s/%s" % (action.id, self.deal.id)

        self.browser_js(
            url,
            """
            (async function () {
                const wait = async (fn, label, tries = 100) => {
                    for (let i = 0; i < tries; i++) {
                        const found = fn();
                        if (found) { return found; }
                        await new Promise(r => setTimeout(r, 100));
                    }
                    throw new Error("introuvable : " + label);
                };

                // 1. le formulaire est ouvert
                await wait(() => document.querySelector('.o_form_view'), "formulaire");

                // 2. les six onglets, dans l'ordre
                const tabs = await wait(() => {
                    const t = document.querySelectorAll('.o_notebook .nav-link');
                    return t.length >= 6 ? t : null;
                }, "onglets");
                const labels = [...tabs].map(t => t.textContent.trim());
                const expected = ["Information client", "Démonstration",
                                  "Devis (non signé)", "Bon de commande",
                                  "Facture", "Clôture"];
                for (let i = 0; i < expected.length; i++) {
                    if (labels[i] !== expected[i]) {
                        throw new Error("onglet " + i + " = " + labels[i]
                                        + " au lieu de " + expected[i]);
                    }
                }

                // 3. ouvrir l'onglet du devis
                [...tabs].find(t => t.textContent.trim() === "Devis (non signé)").click();

                // 4. l'iframe du lecteur PDF est présente et pointe quelque part
                const iframe = await wait(
                    () => document.querySelector('iframe.o_pdfview_iframe'), "iframe PDF");
                if (!iframe.getAttribute('src')) {
                    throw new Error("l'iframe PDF n'a pas de src");
                }

                // 5. la source répond vraiment, et c'est un PDF
                const src = iframe.getAttribute('src');
                const fileUrl = decodeURIComponent(
                    (src.split('file=')[1] || src).split('#')[0]);
                const response = await fetch(fileUrl);
                if (!response.ok) {
                    throw new Error("le PDF renvoie " + response.status);
                }
                const blob = await response.blob();
                if (blob.size < 100) {
                    throw new Error("PDF vide (" + blob.size + " octets)");
                }
                const head = new TextDecoder().decode(
                    await blob.slice(0, 5).arrayBuffer());
                if (head !== "%PDF-") {
                    throw new Error("le contenu ne commence pas par %PDF- : " + head);
                }

                // 6. PDF.js a bien chargé sa visionneuse dans l'iframe
                await wait(() => {
                    try {
                        const doc = iframe.contentDocument;
                        return doc && doc.querySelector('#viewer, .pdfViewer');
                    } catch (e) {
                        return true;  // cross-origin : l'iframe a chargé
                    }
                }, "visionneuse PDF.js");

                console.log("iframe src ok, " + blob.size + " octets de PDF servis");
                console.log("test successful");
            })();
            """,
            login="admin",
            timeout=120,
        )
