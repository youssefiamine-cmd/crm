# Part of the Commercial Jaltest project.
"""Import de prospects depuis un fichier Excel.

Principe : on lit, on valide, on montre. Rien n'est écrit dans res.partner
tant que l'utilisateur n'a pas confirmé l'aperçu. La création se fait ensuite
en un seul create() — donc une seule transaction : si quoi que ce soit échoue,
aucun prospect n'est créé.
"""

import base64
import io
import re
import unicodedata
from datetime import date, datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html_escape

# openpyxl est fourni avec Odoo (il sert à base_import). Aucune installation
# supplémentaire n'est nécessaire.
try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
except ImportError:  # pragma: no cover
    load_workbook = None

# Colonnes attendues, dans l'ordre du modèle à télécharger.
#
# Les libellés et leur ordre sont ceux de la liste Prospects
# (views/res_partner_views.xml:187-198) : un fichier fabriqué en recopiant
# l'écran doit s'importer sans rien renommer. Un modèle qui contredit l'écran
# envoie l'utilisateur droit dans « Aucune colonne Nom n'a été trouvée ».
#
# « Type / Réseau social » n'est plus une colonne de la liste, mais le champ
# reste importé et reste regroupable dans la vue de recherche : il garde donc
# sa place dans le modèle, à la fin, après les huit colonnes affichées.
TEMPLATE_HEADERS = [
    "Entreprise", "Nom complet", "Email", "Téléphone", "Date",
    "Pays", "Intérêts", "État", "Type / Réseau social",
]

# En-têtes reconnus -> champ interne. La clé est déjà normalisée
# (minuscules, sans accent, ponctuation réduite à des espaces).
HEADER_ALIASES = {
    'nom': 'name', 'name': 'name', 'nom du prospect': 'name',
    'raison sociale': 'name', 'societe': 'name', 'client': 'name',
    # Libellé affiché par la liste Prospects pour ce champ (string="Entreprise"
    # sur l'arche). C'est celui que l'utilisateur recopie ; « nom » reste
    # reconnu, les anciens fichiers continuent de passer.
    'entreprise': 'name',
    # Personne à contacter. La correspondance est une recherche exacte sur
    # l'en-tête normalisé, pas une recherche de sous-chaîne : « nom » reste
    # donc la raison sociale et « date de contact » reste la date, sans que
    # ces clés-ci n'y touchent.
    #
    # « contact » seul est volontairement ABSENT. Une colonne intitulée
    # « Contact » porte tout aussi souvent un téléphone ou un email qu'un nom,
    # et l'y faire correspondre écrirait silencieusement un numéro dans le nom
    # de la personne. Un en-tête non reconnu se voit — il est listé dans
    # « Colonnes ignorées » de l'aperçu, avant toute écriture — alors qu'une
    # correspondance erronée ne se voit pas. Ne pas le rajouter.
    'nom complet': 'contact_full_name',
    'nom du contact': 'contact_full_name', 'interlocuteur': 'contact_full_name',
    'personne a contacter': 'contact_full_name',
    'nom et prenom': 'contact_full_name', 'prenom et nom': 'contact_full_name',
    'contact person': 'contact_full_name',
    'email': 'email', 'e mail': 'email', 'mail': 'email', 'courriel': 'email',
    'telephone': 'phone', 'tel': 'phone', 'phone': 'phone',
    'numero': 'phone', 'mobile': 'phone', 'gsm': 'phone',
    'date': 'prospect_date', 'date d entree': 'prospect_date',
    'date prospect': 'prospect_date', 'date de contact': 'prospect_date',
    'type reseau social': 'social_source', 'reseau social': 'social_source',
    'type': 'social_source', 'source': 'social_source',
    'origine': 'social_source', 'canal': 'social_source',
    'pays': 'country_id', 'country': 'country_id',
    'type licence jaltest': 'jaltest_interest_ids',
    'type de licence jaltest': 'jaltest_interest_ids',
    'licence jaltest': 'jaltest_interest_ids', 'type licence': 'jaltest_interest_ids',
    'licence': 'jaltest_interest_ids', 'license': 'jaltest_interest_ids',
    # Libellé affiché par la liste pour ce même champ. Le singulier est là
    # parce qu'il sera écrit : la correspondance est exacte, « interet » ne
    # dérive pas de « interets ».
    'interets': 'jaltest_interest_ids', 'interet': 'jaltest_interest_ids',
    'statut': 'prospect_status', 'status': 'prospect_status', 'etat': 'prospect_status',
}

SOCIAL_ALIASES = {
    'facebook': 'facebook', 'fb': 'facebook', 'face book': 'facebook', 'meta': 'facebook',
    'instagram': 'instagram', 'insta': 'instagram', 'ig': 'instagram',
    'linkedin': 'linkedin', 'linked in': 'linkedin',
    'tiktok': 'tiktok', 'tik tok': 'tiktok',
    'whatsapp': 'whatsapp', 'whats app': 'whatsapp', 'wa': 'whatsapp',
    'site web': 'site_web', 'siteweb': 'site_web', 'site': 'site_web',
    'web': 'site_web', 'website': 'site_web', 'internet': 'site_web',
    'site internet': 'site_web',
    'salon': 'salon', 'foire': 'salon', 'exposition': 'salon',
    'telephone': 'telephone', 'tel': 'telephone', 'phone': 'telephone', 'appel': 'telephone',
    'autre': 'autre', 'other': 'autre', 'divers': 'autre',
}

STATUS_ALIASES = {
    'interesse': 'interested', 'interested': 'interested', 'oui': 'interested',
    'yes': 'interested', 'ok': 'interested', 'chaud': 'interested',
    'tres interesse': 'interested',
    'non interesse': 'not_interested', 'pas interesse': 'not_interested',
    'non': 'not_interested', 'no': 'not_interested',
    'not interested': 'not_interested', 'refus': 'not_interested',
    'a qualifier': 'pending', 'pending': 'pending', 'en attente': 'pending',
    'a relancer': 'pending', 'inconnu': 'pending', 'tiede': 'pending',
}

LICENSE_ALIASES = {
    # « trucks » et ses synonymes pointent désormais CV : les anciens fichiers
    # continuent de s'importer, sur la nouvelle clé.
    'cv': 'cv', 'trucks': 'cv', 'truck': 'cv', 'camion': 'cv',
    'poids lourd': 'cv', 'pl': 'cv', 'vi': 'cv',
    'agv': 'agv', 'agricole': 'agv', 'agri': 'agv',
    'ohw': 'ohw', 'tp': 'ohw', 'travaux publics': 'ohw', 'engins': 'ohw',
    'mhe': 'mhe', 'manutention': 'mhe', 'chariot': 'mhe',
    'chariot elevateur': 'mhe',
    'marine': 'marine', 'bateau': 'marine', 'nautique': 'marine',
    'university': 'university', 'universite': 'university',
    'ecole': 'university', 'formation': 'university',
    # « full » / « complet » n'ont plus de cible : la catégorie a disparu de
    # la liste. Une valeur non reconnue est signalée dans l'aperçu et laisse
    # le champ vide — on n'invente pas une gamme à sa place.
}

# Le fichier fournisseur préfixe chaque valeur : « JALTEST CV », « JALTEST OHW ».
LICENSE_PREFIX = 'jaltest '

# Séparateurs vus dans les fichiers réels : la virgule domine, mais le
# point-virgule et la barre oblique apparaissent selon qui a rempli la ligne.
INTEREST_SEPARATORS = r'[,;/|\n]+'

DATE_FORMATS = ['%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y', '%d.%m.%Y', '%m/%d/%Y', '%d/%m/%y']

# Noms de pays en français -> code ISO.
#
# res_country.name est un jsonb qui ne contient QUE les langues installées.
# Sur une base montée en anglais seul, il vaut {'en_US': 'Belgium'} : « Belgique »
# ne correspond alors à rien du tout, et un fichier français verrait presque
# tous ses pays refusés. Cette table rend la correspondance indépendante des
# langues installées. Les clés sont déjà normalisées (sans accent ni tiret).
COUNTRY_FR = {
    'france': 'FR', 'belgique': 'BE', 'suisse': 'CH', 'luxembourg': 'LU',
    'allemagne': 'DE', 'espagne': 'ES', 'italie': 'IT', 'portugal': 'PT',
    'pays bas': 'NL', 'hollande': 'NL', 'royaume uni': 'GB', 'angleterre': 'GB',
    'irlande': 'IE', 'autriche': 'AT', 'pologne': 'PL', 'roumanie': 'RO',
    'grece': 'GR', 'suede': 'SE', 'norvege': 'NO', 'danemark': 'DK',
    'finlande': 'FI', 'republique tcheque': 'CZ', 'tchequie': 'CZ',
    'hongrie': 'HU', 'bulgarie': 'BG', 'croatie': 'HR', 'slovaquie': 'SK',
    'slovenie': 'SI', 'serbie': 'RS', 'lituanie': 'LT', 'lettonie': 'LV',
    'estonie': 'EE', 'chypre': 'CY', 'malte': 'MT', 'islande': 'IS',
    'maroc': 'MA', 'algerie': 'DZ', 'tunisie': 'TN', 'libye': 'LY',
    'mauritanie': 'MR', 'senegal': 'SN', 'mali': 'ML', 'burkina faso': 'BF',
    'cote d ivoire': 'CI', 'niger': 'NE', 'guinee': 'GN', 'benin': 'BJ',
    'togo': 'TG', 'cameroun': 'CM', 'gabon': 'GA', 'congo': 'CG',
    'republique democratique du congo': 'CD', 'tchad': 'TD',
    'madagascar': 'MG', 'maurice': 'MU', 'egypte': 'EG', 'afrique du sud': 'ZA',
    'turquie': 'TR', 'russie': 'RU', 'ukraine': 'UA',
    'etats unis': 'US', 'canada': 'CA', 'bresil': 'BR', 'mexique': 'MX',
    'argentine': 'AR', 'chine': 'CN', 'japon': 'JP', 'inde': 'IN',
    'australie': 'AU', 'nouvelle zelande': 'NZ', 'arabie saoudite': 'SA',
    'emirats arabes unis': 'AE', 'qatar': 'QA', 'liban': 'LB', 'israel': 'IL',
}

PREVIEW_ROWS = 5


def normalize(value):
    """Minuscules, sans accents, ponctuation réduite, espaces compactés.

    Sert aussi bien aux en-têtes qu'aux valeurs : c'est ce qui rend l'import
    tolérant à « Téléphone », « telephone » et « TELEPHONE  ».
    """
    if value is None:
        return ''
    text = str(value).strip()
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r'[^0-9a-zA-Z]+', ' ', text)
    return ' '.join(text.split()).lower()


def normalize_phone(value):
    """Ne garde que les chiffres, pour comparer deux numéros écrits autrement."""
    return re.sub(r'\D', '', str(value or ''))


def strip_license_prefix(token):
    """Retire le préfixe constant « jaltest » d'un jeton déjà normalisé.

    Le retrait a lieu AVANT la recherche, qui reste exacte : ce n'est pas une
    recherche de sous-chaîne, seulement un préfixe littéral connu que le
    fichier fournisseur ajoute à chaque valeur.
    """
    if token.startswith(LICENSE_PREFIX):
        return token[len(LICENSE_PREFIX):]
    return token


def split_interests(value):
    """« JALTEST CV, JALTEST OHW » -> [('JALTEST CV', 'cv'), ('JALTEST OHW', 'ohw')]

    Retourne des couples (fragment d'origine, jeton normalisé) : le premier
    sert à nommer lisiblement une gamme absente du catalogue, le second à la
    comparer. Une cellule vide donne une liste vide — jamais une exception.
    """
    if value is None:
        return []
    pairs = []
    for fragment in re.split(INTEREST_SEPARATORS, str(value)):
        token = strip_license_prefix(normalize(fragment))
        if token:
            pairs.append((fragment.strip(), token))
    return pairs


class ProspectImport(models.TransientModel):
    _name = 'commercial.prospect.import'
    _description = "Import de prospects depuis un fichier Excel"

    state = fields.Selection(
        selection=[
            ('upload', "Fichier"),
            ('preview', "Aperçu"),
            ('done', "Terminé"),
        ],
        string="Étape",
        default='upload',
        required=True,
    )

    file_data = fields.Binary(string="Fichier Excel (.xlsx)", attachment=False)
    file_name = fields.Char(string="Nom du fichier")

    template_file = fields.Binary(string="Modèle", attachment=False, readonly=True)
    template_file_name = fields.Char(string="Nom du modèle", readonly=True)

    # --- Résultat de l'analyse (aucune écriture dans res.partner) ------
    row_count = fields.Integer(string="Lignes lues", readonly=True)
    valid_count = fields.Integer(string="Lignes valides", readonly=True)
    duplicate_count = fields.Integer(string="Doublons ignorés", readonly=True)
    rejected_count = fields.Integer(string="Lignes rejetées", readonly=True)
    empty_count = fields.Integer(string="Lignes vides ignorées", readonly=True)
    country_unmatched_count = fields.Integer(string="Pays non reconnus", readonly=True)
    ignored_columns = fields.Char(string="Colonnes ignorées", readonly=True)

    preview_html = fields.Html(string="Aperçu", readonly=True, sanitize=False)

    # Libellé distinct de rejected_count : deux champs d'un même modèle ne
    # peuvent pas porter le même, Odoo le signale au chargement.
    rejected_file = fields.Binary(
        string="Fichier des lignes rejetées", attachment=False, readonly=True)
    rejected_file_name = fields.Char(string="Nom du fichier de rejets", readonly=True)

    import_batch = fields.Char(string="Lot d'import", readonly=True)
    created_count = fields.Integer(string="Prospects créés", readonly=True)

    # ------------------------------------------------------------------
    # Modèle vierge
    # ------------------------------------------------------------------
    def action_download_template(self):
        """Produit un .xlsx vide portant exactement les bons en-têtes."""
        self.ensure_one()
        self._check_openpyxl()
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Prospects"
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill("solid", fgColor="4472C4")
        for index, header in enumerate(TEMPLATE_HEADERS, start=1):
            cell = sheet.cell(row=1, column=index, value=header)
            cell.font = header_font
            cell.fill = header_fill
            sheet.column_dimensions[get_column_letter(index)].width = max(len(header) + 4, 14)
        sheet.freeze_panes = "A2"

        stream = io.BytesIO()
        workbook.save(stream)
        self.write({
            'template_file': base64.b64encode(stream.getvalue()),
            'template_file_name': "modele_prospects_jaltest.xlsx",
        })
        return self._download_action('template_file', 'template_file_name')

    def action_download_rejected(self):
        self.ensure_one()
        if not self.rejected_file:
            raise UserError(_("Aucune ligne rejetée à télécharger."))
        return self._download_action('rejected_file', 'rejected_file_name')

    def _download_action(self, field, filename_field):
        return {
            'type': 'ir.actions.act_url',
            'url': (
                '/web/content?model=%s&id=%s&field=%s&filename_field=%s&download=true'
                % (self._name, self.id, field, filename_field)
            ),
            'target': 'self',
        }

    # ------------------------------------------------------------------
    # Lecture et validation
    # ------------------------------------------------------------------
    @api.model
    def _check_openpyxl(self):
        if load_workbook is None:
            raise UserError(_(
                "La bibliothèque openpyxl est introuvable dans cette installation "
                "d'Odoo : impossible de lire ou d'écrire un fichier .xlsx."
            ))

    def _read_sheet(self):
        """Retourne (en-têtes bruts, lignes brutes) de la première feuille."""
        self.ensure_one()
        if not self.file_data:
            raise UserError(_("Veuillez d'abord sélectionner un fichier .xlsx."))
        if self.file_name and not self.file_name.lower().endswith('.xlsx'):
            raise UserError(_(
                "Le fichier « %s » n'est pas un .xlsx.\n"
                "Enregistrez-le au format « Classeur Excel (.xlsx) » puis réessayez.",
                self.file_name,
            ))
        try:
            workbook = load_workbook(
                filename=io.BytesIO(base64.b64decode(self.file_data)),
                data_only=True, read_only=True,
            )
        except Exception as error:
            raise UserError(_(
                "Le fichier n'a pas pu être ouvert comme un classeur Excel.\n"
                "Détail : %s", error,
            )) from error

        sheet = workbook.active
        rows = list(sheet.iter_rows(values_only=True))
        workbook.close()
        if not rows:
            raise UserError(_("Le fichier est vide."))

        # La ligne d'en-tête est la première ligne non vide : un fichier
        # exporté peut commencer par une ligne de titre vide.
        header_index = next(
            (i for i, row in enumerate(rows)
             if any(cell not in (None, '') for cell in row)),
            None,
        )
        if header_index is None:
            raise UserError(_("Le fichier ne contient aucune ligne exploitable."))
        return rows[header_index], rows[header_index + 1:]

    def _map_headers(self, header_row):
        """Associe chaque colonne à un champ. L'ordre n'a aucune importance.

        Les colonnes inconnues sont simplement ignorées : un fichier de
        travail contient souvent des colonnes qui ne nous concernent pas.
        """
        mapping = {}
        ignored = []
        for index, raw in enumerate(header_row):
            key = normalize(raw)
            if not key:
                continue
            field = HEADER_ALIASES.get(key)
            if field and field not in mapping.values():
                mapping[index] = field
            else:
                ignored.append(str(raw).strip())
        return mapping, ignored

    @api.model
    def _build_country_index(self):
        """Index nom normalisé -> id, toutes langues stockées plus le français.

        On lit le jsonb directement : passer par l'ORM ne donnerait que la
        langue de l'utilisateur, alors que le fichier importé peut nommer les
        pays dans une autre. COUNTRY_FR complète le tout, car une base montée
        en anglais seul ne contient aucun nom français.
        """
        index = {}
        by_code = {}
        self.env.cr.execute("SELECT id, code, name FROM res_country")
        for country_id, code, name in self.env.cr.fetchall():
            if code:
                by_code[code.upper()] = country_id
                index.setdefault(normalize(code), country_id)
            if isinstance(name, dict):
                for translation in name.values():
                    if translation:
                        index.setdefault(normalize(translation), country_id)
            elif name:
                index.setdefault(normalize(name), country_id)

        for french_name, code in COUNTRY_FR.items():
            country_id = by_code.get(code)
            if country_id:
                index.setdefault(french_name, country_id)
        return index

    @api.model
    def _build_duplicate_index(self):
        """Emails et téléphones déjà en base, lus une seule fois.

        Une recherche par ligne ferait autant de parcours de res.partner qu'il
        y a de lignes : intenable sur un fichier de deux cents prospects.
        """
        Partner = self.env['res.partner']
        emails, phones = {}, {}
        for partner in Partner.search_fetch(
                [('email', '!=', False)], ['email', 'display_name']):
            emails.setdefault(partner.email.strip().lower(), partner.display_name)
        for partner in Partner.search_fetch(
                [('phone', '!=', False)], ['phone', 'display_name']):
            key = normalize_phone(partner.phone)
            if key:
                phones.setdefault(key, partner.display_name)
        return emails, phones

    @api.model
    def _parse_date(self, value):
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        text = str(value or '').strip()
        if not text:
            return False
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        return False

    def _parse_file(self):
        """Analyse complète. N'écrit rien.

        Retourne un dict : valides, doublons, rejets, compteurs et notes.
        """
        self.ensure_one()
        self._check_openpyxl()
        header_row, data_rows = self._read_sheet()
        mapping, ignored_columns = self._map_headers(header_row)

        # « Nom complet » suffit désormais : le nom de la fiche peut en être
        # tiré ligne par ligne quand Entreprise est vide. Exiger la colonne
        # Entreprise ferait échouer un fichier que l'import sait pourtant lire.
        if not {'name', 'contact_full_name'} & set(mapping.values()):
            raise UserError(_(
                "Aucune colonne « Entreprise » ni « Nom complet » n'a été "
                "trouvée dans le fichier.\n"
                "Colonnes lues : %s\n\n"
                "Téléchargez le modèle pour obtenir les en-têtes attendus.",
                ", ".join(str(cell) for cell in header_row if cell) or "(aucune)",
            ))

        country_index = self._build_country_index()
        existing_emails, existing_phones = self._build_duplicate_index()

        valid, duplicates, rejected = [], [], []
        empty_rows = 0
        seen_emails, seen_phones = set(), set()

        for offset, raw_row in enumerate(data_rows):
            line_number = offset + 2  # +1 en-tête, +1 pour compter à partir de 1

            values = {}
            for index, field in mapping.items():
                cell = raw_row[index] if index < len(raw_row) else None
                values[field] = cell

            # Vide au sens des colonnes qui nous intéressent : une ligne qui ne
            # porte qu'une note dans une colonne ignorée est un résidu de
            # fichier de travail, pas une ligne à rejeter bruyamment.
            if all(value in (None, '') or str(value).strip() == ''
                   for value in values.values()):
                empty_rows += 1
                continue

            name = str(values.get('name') or '').strip()
            # Facultatif : une colonne absente ou une cellule vide n'est pas une
            # anomalie, donc aucune note n'est ajoutée — contrairement au statut
            # ou au pays, où une valeur présente mais illisible doit se voir.
            contact_full_name = str(values.get('contact_full_name') or '').strip()

            # Repli : Entreprise vide, raison sociale posée dans Nom complet.
            # 55 lignes du premier fichier réel étaient dans ce cas et étaient
            # rejetées en « Nom manquant » — elles portaient pourtant presque
            # toutes les gammes exotiques du fichier. Le repli ne s'applique
            # QUE si Entreprise est vide ; une valeur présente n'est jamais
            # remplacée. Il est signalé dans l'aperçu, jamais silencieux.
            name_from_contact = False
            if not name and contact_full_name:
                name = contact_full_name
                name_from_contact = True

            if not name:
                rejected.append({
                    'line': line_number,
                    'raw': raw_row,
                    'reason': "Entreprise et Nom complet manquants",
                })
                continue

            email = str(values.get('email') or '').strip()
            phone = str(values.get('phone') or '').strip()
            notes = []

            # --- Statut : jamais deviné -------------------------------
            raw_status = normalize(values.get('prospect_status'))
            status = STATUS_ALIASES.get(raw_status, 'pending')
            if raw_status and raw_status not in STATUS_ALIASES:
                notes.append("statut « %s » non reconnu -> à qualifier"
                             % str(values.get('prospect_status')).strip())

            # --- Réseau social ----------------------------------------
            raw_social = normalize(values.get('social_source'))
            social = SOCIAL_ALIASES.get(raw_social, False)
            if raw_social and not social:
                notes.append("type « %s » non reconnu"
                             % str(values.get('social_source')).strip())

            # --- Intérêts : plusieurs gammes par cellule ---------------
            # Rien n'est créé ici : _parse_file reste une lecture. Les gammes
            # absentes du catalogue sont seulement retenues, puis créées à la
            # confirmation, après que l'aperçu les a montrées.
            interest_codes, interest_unknown = [], []
            for fragment, token in split_interests(
                    values.get('jaltest_interest_ids')):
                code = LICENSE_ALIASES.get(token)
                if code:
                    if code not in interest_codes:
                        interest_codes.append(code)
                elif fragment not in interest_unknown:
                    interest_unknown.append(fragment)
            if interest_unknown:
                notes.append("intérêt(s) hors catalogue : %s -> seront créés"
                             % ", ".join(interest_unknown))

            # --- Pays : jamais inventé --------------------------------
            raw_country = values.get('country_id')
            country_id = country_index.get(normalize(raw_country)) if raw_country else False
            if raw_country and not country_id:
                notes.append("pays « %s » non trouvé -> laissé vide"
                             % str(raw_country).strip())

            # --- Date --------------------------------------------------
            raw_date = values.get('prospect_date')
            prospect_date = self._parse_date(raw_date)
            if raw_date and not prospect_date:
                notes.append("date « %s » illisible -> laissée vide" % str(raw_date).strip())

            record = {
                'line': line_number,
                'raw': raw_row,
                'name': name,
                'name_from_contact': name_from_contact,
                'contact_full_name': contact_full_name,
                'email': email,
                'phone': phone,
                'prospect_date': prospect_date,
                'social_source': social,
                'country_id': country_id,
                'country_label': str(raw_country).strip() if raw_country else '',
                'interest_codes': interest_codes,
                'interest_unknown': interest_unknown,
                'prospect_status': status,
                'notes': notes,
            }

            # --- Doublons : dans le fichier, puis en base ---------------
            key_email = email.lower()
            key_phone = normalize_phone(phone)
            if key_email and key_email in seen_emails:
                record['reason'] = "Doublon dans le fichier (email %s)" % email
                duplicates.append(record)
                continue
            if not key_email and key_phone and key_phone in seen_phones:
                record['reason'] = "Doublon dans le fichier (téléphone %s)" % phone
                duplicates.append(record)
                continue

            existing = False
            if key_email:
                existing = existing_emails.get(key_email)
                reason = "Email déjà présent dans Odoo (%s)" % email
            elif key_phone:
                # Sans email, on compare sur le téléphone — et seulement là.
                existing = existing_phones.get(key_phone)
                reason = "Téléphone déjà présent dans Odoo (%s)" % phone
            if existing:
                record['reason'] = reason
                record['existing'] = existing
                duplicates.append(record)
                continue

            if key_email:
                seen_emails.add(key_email)
            if key_phone:
                seen_phones.add(key_phone)
            valid.append(record)

        return {
            'valid': valid,
            'duplicates': duplicates,
            'rejected': rejected,
            'empty': empty_rows,
            # Compté sur les seules lignes réellement importées : signaler un
            # pays manquant sur une ligne écartée comme doublon serait faux.
            'country_unmatched': sum(
                1 for row in valid if row['country_label'] and not row['country_id']),
            'ignored_columns': ignored_columns,
            # Montré dans l'aperçu AVANT toute écriture : c'est cette
            # confirmation qui rend la création automatique acceptable.
            'interests_to_create': sorted({
                label for row in valid for label in row['interest_unknown']}),
            # Lignes dont le nom vient de « Nom complet » faute d'Entreprise :
            # montrées avant confirmation, comme les gammes à créer.
            'name_fallback': [row['name'] for row in valid
                              if row['name_from_contact']],
            'header_row': header_row,
            'total': len(data_rows) - empty_rows,
        }

    # ------------------------------------------------------------------
    # Catalogue des gammes
    # ------------------------------------------------------------------
    def _resolve_interests(self, result):
        """code -> id, en créant les gammes absentes en un seul create().

        Appelé depuis action_import et nulle part ailleurs : l'aperçu doit
        rester une lecture. Une recherche par ligne referait le tour du
        catalogue autant de fois qu'il y a de lignes — même règle que pour
        l'index des pays et celui des doublons.
        """
        Interest = self.env['jaltest.interest']
        by_code = {
            interest.code: interest.id
            for interest in Interest.with_context(active_test=False).search([])
        }

        missing = {}
        for row in result['valid']:
            for code in row['interest_codes']:
                if code not in by_code:
                    missing.setdefault(code, code.upper())
            for label in row['interest_unknown']:
                code = strip_license_prefix(normalize(label))
                if code and code not in by_code:
                    missing.setdefault(code, label.strip().upper())

        if missing:
            created = Interest.create([
                # sequence 90 : les gammes créées à la volée se rangent sous
                # les six du catalogue au lieu de s'y intercaler.
                {'name': name, 'code': code, 'sequence': 90}
                for code, name in sorted(missing.items())
            ])
            by_code.update({interest.code: interest.id for interest in created})
        return by_code

    def _interest_ids_for(self, row, by_code):
        """Les ids de toutes les gammes d'une ligne, dans l'ordre du fichier."""
        ids = []
        for code in row['interest_codes']:
            if code in by_code and by_code[code] not in ids:
                ids.append(by_code[code])
        for label in row['interest_unknown']:
            code = strip_license_prefix(normalize(label))
            if code in by_code and by_code[code] not in ids:
                ids.append(by_code[code])
        return ids

    # ------------------------------------------------------------------
    # Étape 1 : aperçu
    # ------------------------------------------------------------------
    def action_preview(self):
        """Analyse le fichier et montre le résultat. Aucun prospect créé."""
        self.ensure_one()
        result = self._parse_file()

        rejected_file = False
        if result['rejected'] or result['duplicates']:
            rejected_file = base64.b64encode(self._build_rejected_workbook(result))

        self.write({
            'state': 'preview',
            'row_count': result['total'],
            'valid_count': len(result['valid']),
            'duplicate_count': len(result['duplicates']),
            'rejected_count': len(result['rejected']),
            'empty_count': result['empty'],
            'country_unmatched_count': result['country_unmatched'],
            'ignored_columns': ", ".join(result['ignored_columns']) or False,
            'preview_html': self._build_preview_html(result),
            'rejected_file': rejected_file,
            'rejected_file_name': "prospects_rejetes.xlsx" if rejected_file else False,
        })
        return self._reopen()

    def _build_preview_html(self, result):
        """Tableau des premières lignes telles qu'elles seront écrites."""
        social_labels = dict(self.env['res.partner']._fields['social_source'].selection)
        status_labels = dict(self.env['res.partner']._fields['prospect_status'].selection)
        # Le catalogue est lu une fois pour libeller les gammes de l'aperçu.
        # Celles qui n'existent pas encore n'ont pas d'enregistrement : on
        # affiche alors le fragment du fichier tel quel.
        interest_names = {
            interest.code: interest.name
            for interest in self.env['jaltest.interest']
                                .with_context(active_test=False).search([])
        }
        countries = {
            country.id: country.display_name
            for country in self.env['res.country'].browse(
                [row['country_id'] for row in result['valid'][:PREVIEW_ROWS]
                 if row['country_id']]
            )
        }

        parts = []

        if not result['valid']:
            parts.append(
                '<div class="alert alert-warning" role="status">'
                'Aucune ligne valide à importer.</div>'
            )
        else:
            parts.append(
                '<p class="text-muted mb-2">Les %s premières lignes telles '
                'qu\'elles seront enregistrées :</p>'
                % min(PREVIEW_ROWS, len(result['valid']))
            )
            parts.append(
                '<table class="table table-sm table-bordered">'
                '<thead class="table-light"><tr>'
                '<th>Ligne</th><th>Nom</th><th>Nom complet</th>'
                '<th>Email</th><th>Téléphone</th>'
                '<th>Date</th><th>Type / Réseau social</th><th>Pays</th>'
                '<th>Intérêts</th><th>Statut</th></tr></thead><tbody>'
            )
            for row in result['valid'][:PREVIEW_ROWS]:
                country_cell = (
                    html_escape(countries.get(row['country_id'], ''))
                    if row['country_id']
                    else '<span class="text-danger">— (%s)</span>'
                         % html_escape(row['country_label'] or 'vide')
                )
                social_cell = (
                    html_escape(social_labels.get(row['social_source'], ''))
                    if row['social_source'] else '<span class="text-muted">—</span>'
                )
                # Toutes les gammes de la ligne, pas une seule : c'est
                # précisément ce que l'aperçu ne montrait pas jusqu'ici.
                labels = [interest_names.get(code, code.upper())
                          for code in row['interest_codes']]
                labels += ['%s (nouveau)' % label
                           for label in row['interest_unknown']]
                interests_cell = (
                    html_escape(", ".join(labels)) if labels
                    else '<span class="text-muted">—</span>'
                )
                # Le repli se voit sur la ligne concernée, pas seulement dans
                # le compte global : c'est là que l'utilisateur regarde.
                name_cell = html_escape(row['name'])
                if row['name_from_contact']:
                    name_cell += (' <span class="badge text-bg-warning">'
                                  'via Nom complet</span>')
                parts.append(
                    '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>'
                    '<td>%s</td><td>%s</td><td>%s</td><td>%s</td>'
                    '<td><b>%s</b></td></tr>' % (
                        row['line'],
                        name_cell,
                        html_escape(row['contact_full_name'] or '—'),
                        html_escape(row['email'] or '—'),
                        html_escape(row['phone'] or '—'),
                        html_escape(fields.Date.to_string(row['prospect_date']) or '—'),
                        social_cell,
                        country_cell,
                        interests_cell,
                        html_escape(status_labels.get(row['prospect_status'], '')),
                    )
                )
            parts.append('</tbody></table>')

        # Le repli sur « Nom complet » change le nom de la fiche : il doit se
        # lire avant confirmation, pas se découvrir dans la liste après coup.
        if result['name_fallback']:
            shown = result['name_fallback'][:10]
            parts.append(
                '<div class="alert alert-warning" role="status">'
                '<b>%s ligne(s) sans Entreprise :</b> le nom de la fiche est '
                'repris de « Nom complet ». %s%s</div>' % (
                    len(result['name_fallback']),
                    html_escape(", ".join(shown)),
                    ", …" if len(result['name_fallback']) > len(shown) else "",
                ))

        # La création automatique n'est acceptable que parce qu'elle est
        # annoncée ici, avant toute écriture, sur l'écran qu'il faut valider.
        if result['interests_to_create']:
            parts.append(
                '<div class="alert alert-info" role="status">'
                'Intérêts absents du catalogue, qui seront créés à la '
                'confirmation : <b>%s</b></div>'
                % html_escape(", ".join(result['interests_to_create'])))

        notes = [
            (row['line'], note)
            for row in result['valid'] for note in row['notes']
        ]
        if notes:
            parts.append(
                '<div class="alert alert-info" role="status">'
                '<b>Valeurs non reconnues, laissées vides ou ramenées à '
                '« À qualifier » :</b><ul class="mb-0">'
            )
            for line, note in notes[:15]:
                parts.append('<li>Ligne %s : %s</li>' % (line, html_escape(note)))
            if len(notes) > 15:
                parts.append('<li>… et %s autre(s).</li>' % (len(notes) - 15))
            parts.append('</ul></div>')

        if result['rejected']:
            parts.append(
                '<div class="alert alert-danger" role="status">'
                '<b>Lignes rejetées :</b><ul class="mb-0">'
            )
            for row in result['rejected'][:10]:
                parts.append('<li>Ligne %s : %s</li>'
                             % (row['line'], html_escape(row['reason'])))
            if len(result['rejected']) > 10:
                parts.append('<li>… et %s autre(s).</li>' % (len(result['rejected']) - 10))
            parts.append('</ul></div>')

        if result['duplicates']:
            parts.append(
                '<div class="alert alert-warning" role="status">'
                '<b>Doublons ignorés :</b><ul class="mb-0">'
            )
            for row in result['duplicates'][:10]:
                parts.append('<li>Ligne %s — %s : %s</li>' % (
                    row['line'], html_escape(row['name']), html_escape(row['reason'])))
            if len(result['duplicates']) > 10:
                parts.append('<li>… et %s autre(s).</li>' % (len(result['duplicates']) - 10))
            parts.append('</ul></div>')

        if result['ignored_columns']:
            parts.append(
                '<p class="text-muted small mb-0">Colonnes ignorées : %s</p>'
                % html_escape(", ".join(result['ignored_columns']))
            )
        return "".join(parts)

    def _build_rejected_workbook(self, result):
        """Classeur des lignes non importées, avec le motif, pour correction."""
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Lignes non importées"

        headers = [str(cell) if cell is not None else ''
                   for cell in result['header_row']] + ["Motif"]
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill("solid", fgColor="C00000")
        for index, header in enumerate(headers, start=1):
            cell = sheet.cell(row=1, column=index, value=header)
            cell.font = header_font
            cell.fill = header_fill
            sheet.column_dimensions[get_column_letter(index)].width = max(len(header) + 4, 16)
        sheet.freeze_panes = "A2"

        line = 2
        for row in result['rejected'] + result['duplicates']:
            for index, value in enumerate(row['raw'], start=1):
                sheet.cell(row=line, column=index,
                           value='' if value is None else str(value))
            sheet.cell(row=line, column=len(headers), value=row['reason'])
            line += 1

        stream = io.BytesIO()
        workbook.save(stream)
        return stream.getvalue()

    # ------------------------------------------------------------------
    # Étape 2 : écriture
    # ------------------------------------------------------------------
    def action_import(self):
        """Crée les prospects. Un seul create() — une seule transaction.

        Le fichier est ré-analysé plutôt que de rejouer l'aperçu : si un
        partenaire a été créé entre-temps, le doublon est vu maintenant.
        """
        self.ensure_one()
        result = self._parse_file()
        if not result['valid']:
            raise UserError(_(
                "Aucune ligne valide à importer : rien n'a été écrit.\n"
                "Téléchargez le fichier des lignes rejetées pour voir pourquoi."
            ))

        batch = "%s — %s" % (
            self.file_name or "import",
            fields.Datetime.to_string(fields.Datetime.now()),
        )
        # Les gammes manquantes sont créées ici, une seule fois pour tout le
        # fichier, et seulement après que l'aperçu les a annoncées.
        by_code = self._resolve_interests(result)
        vals_list = [{
            'name': row['name'],
            'contact_full_name': row['contact_full_name'] or False,
            'email': row['email'] or False,
            'phone': row['phone'] or False,
            'prospect_date': row['prospect_date'] or False,
            'social_source': row['social_source'] or False,
            'country_id': row['country_id'] or False,
            # (6, 0, …) et jamais (4, …) : le lien 4 n'ajoute que, il ne
            # retire jamais — voir CLAUDE.md.
            'jaltest_interest_ids': [(6, 0, self._interest_ids_for(row, by_code))],
            'prospect_status': row['prospect_status'],
            'commercial_stage': 'prospect',
            'commercial_user_id': self.env.user.id,
            'import_batch': batch,
            'is_company': True,
        } for row in result['valid']]

        partners = self.env['res.partner'].create(vals_list)

        self.write({
            'state': 'done',
            'import_batch': batch,
            'created_count': len(partners),
            'duplicate_count': len(result['duplicates']),
            'rejected_count': len(result['rejected']),
        })
        return self._reopen()

    def action_open_imported(self):
        """Ouvre la liste des prospects issus de ce lot."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Prospects importés"),
            'res_model': 'res.partner',
            'view_mode': 'list,form',
            'domain': [('import_batch', '=', self.import_batch)],
            'target': 'current',
        }

    def _reopen(self):
        """Réaffiche le même assistant, à l'étape suivante."""
        return {
            'type': 'ir.actions.act_window',
            'name': _("Importer des prospects"),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }
