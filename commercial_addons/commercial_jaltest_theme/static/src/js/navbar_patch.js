// Part of the Commercial Jaltest project.
//
// Neutralise adapt() sur le NavBar, et RIEN d'autre.
//
// POURQUOI CE FICHIER EXISTE — a lire avant de le supprimer.
//
// layout.scss sort .o_menu_sections de la barre pour en faire une colonne
// fixe de 230 px a gauche. Le coeur ne l'entend pas ainsi : adapt()
// (navbar.js:127) MESURE cette liste et deplace dans un menu « + » tout ce
// qui, selon lui, deborde.
//
//     const sectionsAvailableWidth = getBoundingClientRect.call(sectionsMenu).width;
//     const sectionsTotalWidth = sections.reduce((sum, s) => sum + …width, 0);
//     if (sectionsAvailableWidth < sectionsTotalWidth) { … s.classList.add("d-none") }
//
// En colonne, align-items vaut stretch par defaut : chaque entree fait donc
// 230 px de large, et cinq entrees totalisent 1150 px. 230 < 1150 : la branche
// de debordement part. Pire, elle part des la PREMIERE entree, puisque le
// compteur demarre a 46 (la largeur reservee au bouton « + ») et que
// 230 < 46 + 230. Les cinq menus recoivent d-none et atterrissent tous dans le
// « + » : la colonne s'affiche vide, avec un seul bouton dedans.
//
// Aucune regle CSS ne rattrape cela. Forcer display sur .d-none ne suffit pas :
// currentAppSectionsExtra contient toujours les sections, qui s'affichent alors
// DEUX fois, dans la colonne et dans le « + ». Et getBoundingClientRect rend la
// boite transformee, donc un transform: scale() reduit la mesure avec le rendu.
//
// PORTEE — le correctif dit « ne mesure pas », il ne retouche pas le DOM.
// C'est le motif le plus etroit disponible : la voie du template (t-inherit)
// aurait deplace les noeuds que adapt() mesure, donc change ce que mesurent
// aussi les autres lecteurs de cette arborescence.
//
// SOUS 768 px, COMPORTEMENT D'ODOO INTACT. La barre laterale n'existe pas a
// cette taille : navbar.xml enveloppe les sections dans
// <t t-if="!this.ui.isSmall">, et isSmall vaut size <= SIZES.SM
// (ui_service.js:151), soit 767 px au plus. Sans la colonne, la logique de
// debordement du coeur redevient la bonne, et c'est elle qui doit tourner.
// (Elle sort de toute facon des son propre garde-fou `if (!sectionsMenu)` :
// le noeud n'est pas rendu. L'appel a super reste explicite pour que le jour
// ou ce t-if changera, le mobile suive le coeur sans qu'on y pense.)
//
// FRAGILITE ASSUMEE — c'est une methode INTERNE du client web, sans contrat de
// stabilite. Une mise a jour d'Odoo peut la renommer, la decouper ou changer sa
// facon de mesurer. Le symptome serait alors soit une colonne vide avec un
// bouton « + », soit un patch qui ne s'applique plus du tout. Relire
// navbar.js:127 avant de conclure a un probleme de CSS.

import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";

patch(NavBar.prototype, {
    /**
     * @override
     * Sur grand ecran, la colonne laterale rend la mesure de adapt() fausse :
     * on ne l'execute pas. Sur petit ecran, on rend la main au coeur.
     */
    async adapt() {
        if (this.ui.isSmall) {
            return super.adapt();
        }
    },
});
