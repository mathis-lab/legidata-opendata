-- Jeu de données de la CI : tables raw_* au format de prod (colonnes lues par dbt) et une
-- chaîne complète réelle, la loi n° 2025-732 (ppl24-026 au Sénat, DLR5L17N50724 à l'AN,
-- NOR MENX2505055L), plus un dossier Sénat seul et un dossier AN seul.
-- Les tables raw_an / raw_dila sont celles de `legidata ingest` ; raw_senat reprend les
-- colonnes utiles des dumps Dosleg / Ameli (types simplifiés).

CREATE TABLE IF NOT EXISTS raw_an.document (
    archive text NOT NULL, legislature integer NOT NULL, dataset text NOT NULL,
    member text NOT NULL, uid text, tag text NOT NULL, xml xml, json jsonb
);
CREATE TABLE IF NOT EXISTS raw_dila.document (
    fonds text NOT NULL, path text NOT NULL, id text NOT NULL, kind text NOT NULL,
    xml text NOT NULL, archive text NOT NULL, PRIMARY KEY (fonds, path)
);

DROP TABLE IF EXISTS raw_senat.dosleg_loi, raw_senat.dosleg_typloi, raw_senat.dosleg_etaloi,
    raw_senat.dosleg_lecture, raw_senat.dosleg_lecass, raw_senat.dosleg_typlec,
    raw_senat.dosleg_date_seance, raw_senat.ameli_amd, raw_senat.ameli_txt_ameli,
    raw_senat.ameli_sor, raw_senat.ameli_irr, raw_senat.ameli_ses, raw_senat.ameli_sub, raw_senat.ameli_amdsen,
    raw_senat.ameli_grppol_ameli, raw_senat.ameli_avicom, raw_senat.ameli_avigvt,
    raw_senat.ameli_ent, raw_senat.ameli_com_ameli,
    raw_senat.dosleg_scr, raw_senat.dosleg_votsen, raw_senat.dosleg_amescr, raw_senat.dosleg_posvot,
    raw_senat.dosleg_stavot, raw_senat.dosleg_titsen, raw_senat.ameli_sen_ameli,
    raw_senat.dosleg_texte, raw_senat.dosleg_rap, raw_senat.dosleg_lecassrap, raw_senat.dosleg_ecr,
    raw_senat.dosleg_auteur, raw_senat.dosleg_qua, raw_senat.dosleg_typaut;

CREATE TABLE raw_senat.dosleg_loi (
    loicod character(12), typloicod character(5), etaloicod character(2), numero character(10),
    signet varchar(50), loient character(80), loitit varchar(255), loiint varchar(1000),
    url_jo varchar(100), loidatjo timestamp, date_loi timestamp, url_an varchar(255),
    proaccdat timestamp
);
CREATE TABLE raw_senat.dosleg_typloi (typloicod character(5), typloilib varchar(100));
CREATE TABLE raw_senat.dosleg_etaloi (etaloicod character(2), etaloilib varchar(100));
CREATE TABLE raw_senat.dosleg_lecture (
    lecidt numeric, loicod character(12), typleccod character(6), leccom varchar(255)
);
CREATE TABLE raw_senat.dosleg_lecass (
    lecassidt character(15), lecidt numeric, codass character(1), ordreass integer
);
CREATE TABLE raw_senat.dosleg_typlec (typleccod character(6), typleclib varchar(100), typlecord integer);
CREATE TABLE raw_senat.dosleg_date_seance (lecidt numeric, date_s timestamp, code numeric, statut varchar(10));
CREATE TABLE raw_senat.ameli_txt_ameli (
    id integer, num character(10), doslegsignet varchar(50), lecid integer, sesdepid integer,
    natid integer
);
CREATE TABLE raw_senat.ameli_amd (
    id integer, num character(10), sorid character(1), txtid integer, datdep timestamp, obj text,
    dis text, subid integer, alinea integer, libgrp varchar(100), avcid character(1), avgid character(1),
    irrid integer, etaid integer, nomentid integer
);
CREATE TABLE raw_senat.ameli_ent (id integer, typ character(1));
CREATE TABLE raw_senat.ameli_com_ameli (entid integer, lil varchar(255));
CREATE TABLE raw_senat.ameli_ses (id integer, typid integer, ann bigint, lil varchar(100));
CREATE TABLE raw_senat.ameli_sub (id integer, txtid integer, lib varchar(255));
CREATE TABLE raw_senat.ameli_amdsen (
    amdid integer, senid integer, rng bigint, qua varchar(10), nomuse varchar(60),
    prenomuse varchar(60), grpid integer
);
CREATE TABLE raw_senat.ameli_grppol_ameli (entid integer, libcou varchar(100));
CREATE TABLE raw_senat.ameli_avicom (id character(1), lib varchar(60));
CREATE TABLE raw_senat.ameli_avigvt (id character(1), lib varchar(60));
CREATE TABLE raw_senat.ameli_sor (id character(1), lib varchar(60), cod varchar(10), typ character(1));
CREATE TABLE raw_senat.ameli_irr (id integer, lib varchar(255), cod varchar(10), libirr varchar(255));
CREATE TABLE raw_senat.dosleg_scr (
    sesann bigint, scrnum bigint, code bigint, scrint varchar(4000), scrdat timestamp, scrpou bigint,
    scrcon bigint, scrvot bigint, scrsuf bigint, scrvotsea bigint, scrsufsea bigint, scrpousea bigint,
    scrconsea bigint
);
CREATE TABLE raw_senat.dosleg_votsen (
    sesann bigint, scrnum bigint, senmat character(6), posvotcod character(1), titsencod character(1),
    stavotidt varchar(2), senmatdel character(6)
);
CREATE TABLE raw_senat.dosleg_amescr (sesann bigint, scrnum bigint, amescrnum varchar(20));
CREATE TABLE raw_senat.dosleg_posvot (posvotcod character(1), posvotlib varchar(20));
CREATE TABLE raw_senat.dosleg_stavot (stavotidt varchar(2), stavotlib varchar(100));
CREATE TABLE raw_senat.dosleg_titsen (titsencod character(1), titsenlib varchar(50));
CREATE TABLE raw_senat.dosleg_texte (
    texcod integer, oritxtcod character(6), typtxtcod character(3), lecassidt character(15),
    sesann integer, texnum integer, txtoritxtdat timestamp, texurl character(255)
);
CREATE TABLE raw_senat.dosleg_rap (rapcod integer, coddenrap character(5), rapnum integer, date_depot timestamp);
CREATE TABLE raw_senat.dosleg_lecassrap (rapcod integer, lecassidt character(15), lecassrapord integer);
CREATE TABLE raw_senat.dosleg_ecr (
    rapcod integer, ecrnumtri integer, autcod character(10), texcod integer, ecrnum integer,
    typedoc character(1), signataire character(1), docidt integer, ecrqua varchar(50)
);
CREATE TABLE raw_senat.dosleg_auteur (
    autcod character(10), quacod character(2), typautcod character(3), nomuse varchar(60),
    prenom varchar(60), autfct varchar(255)
);
CREATE TABLE raw_senat.dosleg_qua (quacod character(2), qualic varchar(12), quaabr varchar(12));
CREATE TABLE raw_senat.dosleg_typaut (typautcod character(3), typautlib varchar(36));
CREATE TABLE raw_senat.ameli_sen_ameli (
    entid integer, grpid integer, mat character(6), qua varchar(12), nomuse varchar(64), prenomuse varchar(64)
);

INSERT INTO raw_senat.dosleg_typloi VALUES ('ppl', 'Proposition de loi'), ('pjl', 'Projet de loi');
INSERT INTO raw_senat.dosleg_etaloi VALUES ('01', 'en cours de discussion'),
    ('04', 'promulgué ou adopté (ppr)'), ('05', 'caduc');
INSERT INTO raw_senat.dosleg_typlec VALUES ('1', 'Première lecture', 1),
    ('4', 'Commission mixte paritaire', 100);
INSERT INTO raw_senat.dosleg_loi VALUES
    ('75103', 'ppl', '04', '2025-732', 'ppl24-026',
     'Lutte contre l''antisémitisme dans l''enseignement supérieur',
     'relative à la lutte contre l''antisémitisme dans l''enseignement supérieur',
     'relative à la lutte contre l''antisémitisme, le racisme, les discriminations, les violences et la haine dans l''enseignement supérieur',
     'http://www.legifrance.gouv.fr/UnTexteDeJorf.do?numjo=MENX2505055L', '2025-08-01', '2025-07-31',
     'http://www.assemblee-nationale.fr/17/dossiers/DLR5L17N50724.asp', '2025-01-22'),
    ('s97980125', 'ppl', '05', NULL, 's97980125', 'Anciens combattants et victimes de guerre',
     'sur la retraite des stagiaires de la formation professionnelle', NULL, NULL, NULL, NULL, NULL, NULL);
INSERT INTO raw_senat.dosleg_lecture VALUES (88190, '75103', '1', 'Première lecture'),
    (89610, '75103', '4', 'Commission mixte paritaire (accord)');
INSERT INTO raw_senat.dosleg_lecass VALUES ('98948', 88190, 'S', 1), ('100125', 88190, 'A', 2),
    ('100609', 89610, 'I', 1);
-- date_seance.lecidt porte l'identifiant du passage (lecass.lecassidt).
INSERT INTO raw_senat.dosleg_date_seance VALUES (98948, '2025-02-19', 1, NULL), (98948, '2025-02-20', 2, NULL);
-- Deux scrutins publics : l'amendement n° 12 (intitulé à apostrophe Windows-1252), l'ensemble.
INSERT INTO raw_senat.dosleg_scr VALUES
    (2024, 150, 1, 'sur l''amendement n° 12 de M. Lafon à l' || chr(146) || 'article 3 de la proposition de loi relative à la lutte contre l''antisémitisme',
     '2025-02-19', 200, 120, 330, 320, 330, 320, 200, 120),
    (2024, 151, 2, 'sur l''ensemble de la proposition de loi relative à la lutte contre l''antisémitisme',
     '2025-02-20', 320, 0, 340, 320, NULL, NULL, NULL, NULL);
INSERT INTO raw_senat.dosleg_amescr VALUES (2024, 150, '12');
INSERT INTO raw_senat.dosleg_posvot VALUES ('1', 'pour'), ('2', 'contre'), ('3', 'abstention'), ('4', 'non-votant');
INSERT INTO raw_senat.dosleg_stavot VALUES ('0', 'Sans statut'), ('8', 'Président de séance');
INSERT INTO raw_senat.dosleg_titsen VALUES ('0', 'Sénateur'), ('1', 'Président');
INSERT INTO raw_senat.dosleg_votsen VALUES (2024, 150, '19050R', '1', '0', '0', NULL),
    (2024, 150, '20031K', '2', '0', '0', '19050R'), (2024, 150, '19001A', '4', '1', '8', NULL),
    (2024, 151, '19050R', '1', '0', '0', NULL), (2024, 151, '20031K', '3', '0', '0', NULL),
    -- scrutin 152 : votes publiés sans ligne dans scr
    (2024, 152, '19050R', '1', '0', '0', NULL), (2024, 152, '20031K', '2', '0', '0', NULL);
-- Groupe actuel de M. Lafon : LIRT ; ses signatures de février 2025 le disent UC, groupe
-- retenu pour ses votes de février (int_senat_groupes).
INSERT INTO raw_senat.ameli_sen_ameli VALUES (501, 14, '19050R', 'M.', 'LAFON', 'Laurent'),
    (503, 12, '20031K', 'M.', 'OUZOULIAS', 'Pierre');
INSERT INTO raw_senat.ameli_sor VALUES ('A', 'Adopté', 'A', 'S'), ('3', 'Rejeté', 'RJ', 'C');
INSERT INTO raw_senat.ameli_irr VALUES (1, 'art 40 de la Constitution', '40', 'Irrecevable art. 40 C');
INSERT INTO raw_senat.ameli_txt_ameli VALUES (101, '336', 'ppl24-026', 1, 59, 2),
    (102, '125', 's97980125', 1, NULL, 2);
INSERT INTO raw_senat.ameli_ses VALUES (59, 1, 2024, '2024-2025');
INSERT INTO raw_senat.ameli_sub VALUES (7, 101, 'Article 3');
INSERT INTO raw_senat.ameli_amd VALUES
    (1, '12', 'A', 101, '2025-02-17 10:00', '<p>Précision</p>',
     '<p>Alinéa 4</p><p>Remplacer les mots&#160;:</p><p>&#171;&#160;peut prendre&#160;&#187;</p><p>par le mot&#160;:</p><p>&#171;&#160;prend&#160;&#187;</p>',
     7, 4, NULL, 'F', 'S', NULL),
    (2, '13', '3', 101, '2025-02-17 11:00', NULL, '<p>Supprimer cet article.</p>', 7, NULL, 'CRCE-K', 'D', 'D', NULL);
-- Dossier Sénat seul : amendement déclaré irrecevable (art. 40), sans sort dans Ameli.
INSERT INTO raw_senat.ameli_amd (id, num, sorid, txtid, datdep, dis, subid, irrid)
    VALUES (3, 'COM-3', NULL, 102, '1998-02-10 09:00', '<p>Créer une charge.</p>', NULL, 1);
-- Amendement du Gouvernement (entité B, sans signataire) et amendement retiré avant réunion
-- (etaid 8, sans sort).
INSERT INTO raw_senat.ameli_amd (id, num, sorid, txtid, datdep, dis, subid, etaid, nomentid) VALUES
    (4, '14', 'A', 102, '1998-02-10 11:00', '<p>Supprimer cet article.</p>', NULL, 9, 5),
    (5, 'COM-4', NULL, 102, '1998-02-10 10:00', '<p>Supprimer cet article.</p>', NULL, 8, 19);
INSERT INTO raw_senat.ameli_ent VALUES (5, 'B'), (19, 'C');
INSERT INTO raw_senat.ameli_com_ameli VALUES (19, 'commission des lois');
INSERT INTO raw_senat.ameli_amdsen VALUES (1, 501, 0, 'M.', 'LAFON', 'Laurent', 9), (1, 502, 1, 'Mme', 'BILLON', 'Annick', 9),
    (2, 503, 0, 'M.', 'OUZOULIAS', 'Pierre', NULL), (3, 504, 0, 'M.', 'KHALIFÉ', 'Khalifé', NULL);
-- Texte déposé n° 26 (2 auteurs, 1 cosignataire), rapport au fond n° 315 (Sénat), rapport
-- n° 1187 de l'AN (rapporteur député, comme Dosleg le publie).
INSERT INTO raw_senat.dosleg_texte VALUES
    (150001, '1     ', '1  ', '98948          ', 2024, 26, '2024-10-09', 'ppl24-026.html'),
    (150002, '29    ', '1  ', '98948          ', 2024, 336, '2025-02-12', 'ppl24-336.html');
INSERT INTO raw_senat.dosleg_rap VALUES (120001, 'LEGIS', 315, '2025-02-12'), (120002, 'LEGIS', 1187, '2025-04-02');
INSERT INTO raw_senat.dosleg_lecassrap VALUES (120001, '98948          ', 0), (120002, '100125         ', 0);
INSERT INTO raw_senat.dosleg_ecr VALUES
    (NULL, 1, '19050R', 150001, 1, 'T', 'o', NULL, NULL), (NULL, 2, '20031K', 150001, 2, 'T', 'o', NULL, NULL),
    (NULL, 3, '21081H', 150001, 3, 'T', 'n', NULL, NULL),
    (120001, 1, '21081H', NULL, 4, 'R', 'o', NULL, NULL), (120002, 1, '115588', NULL, 5, 'R', 'o', NULL, NULL);
INSERT INTO raw_senat.dosleg_auteur VALUES ('19050R', '1 ', '1  ', 'LAFON', 'Laurent', NULL),
    ('20031K', '1 ', '1  ', 'OUZOULIAS', 'Pierre', NULL), ('21081H', '1 ', '1  ', 'KHALIFÉ', 'Khalifé', NULL),
    ('115588', '2 ', '3  ', 'VIDAL', 'Annie', NULL);
INSERT INTO raw_senat.dosleg_qua VALUES ('1 ', 'Monsieur', 'M.'), ('2 ', 'Madame', 'Mme');
INSERT INTO raw_senat.dosleg_typaut VALUES ('1  ', 'sénateur'), ('3  ', 'député'), ('4  ', 'ministre');
INSERT INTO raw_senat.ameli_grppol_ameli VALUES (9, 'UC'), (14, 'LIRT');
INSERT INTO raw_senat.ameli_avicom VALUES ('F', 'Favorable'), ('D', 'Défavorable'), ('N', 'Néant');
INSERT INTO raw_senat.ameli_avigvt VALUES ('S', 'Sagesse du Sénat'), ('D', 'Défavorable');

DELETE FROM raw_an.document WHERE archive = 'ci';
INSERT INTO raw_an.document (archive, legislature, dataset, member, uid, tag, xml) VALUES
('ci', 17, 'loi/dossiers_legislatifs/Dossiers_Legislatifs', 'x.xml', 'DLR5L17N50724', 'dossierParlementaire',
'<dossierParlementaire xmlns="http://schemas.assemblee-nationale.fr/referentiel" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="DossierLegislatif_Type">
  <uid>DLR5L17N50724</uid><legislature>17</legislature>
  <titreDossier><titre>Lutte contre l''antisémitisme &amp; le racisme dans l''enseignement supérieur</titre>
    <titreChemin>lutte_antisemitisme_enseignement_superieur</titreChemin>
    <senatChemin>http://www.senat.fr/dossier-legislatif/ppl24-026.html</senatChemin></titreDossier>
  <procedureParlementaire><code>1</code><libelle>Proposition de loi ordinaire</libelle></procedureParlementaire>
  <initiateur><acteurs><acteur><acteurRef>PA703518</acteurRef><mandatRef>PM1</mandatRef></acteur></acteurs>
    <organes><organe><organeRef><uid>PO78718</uid></organeRef></organe></organes></initiateur>
  <actesLegislatifs>
    <acteLegislatif xsi:type="Etape_Type"><uid>L17-SN1-50724</uid><codeActe>SN1</codeActe>
      <libelleActe><nomCanonique>1ère lecture (1ère assemblée saisie)</nomCanonique></libelleActe>
      <organeRef>PO78718</organeRef><dateActe xsi:nil="true"/>
      <actesLegislatifs>
        <acteLegislatif xsi:type="DepotInitiative_Type"><uid>L17-SN1-DEPOT-50724</uid><codeActe>SN1-DEPOT</codeActe>
          <libelleActe><nomCanonique>Dépôt</nomCanonique></libelleActe><organeRef>PO78718</organeRef>
          <dateActe>2024-10-09T00:00:00.000+02:00</dateActe><texteAssocie>PIONSNR5S299B0026</texteAssocie></acteLegislatif>
        <acteLegislatif xsi:type="ProcedureAccelere_Type"><uid>L17-VD1PA</uid><codeActe>SN1-PROCACC</codeActe>
          <libelleActe><nomCanonique>Le gouvernement déclare l''urgence / engage la procédure accélérée</nomCanonique></libelleActe>
          <organeRef>PO873634</organeRef><dateActe>2025-01-22T00:00:00.000+01:00</dateActe></acteLegislatif>
      </actesLegislatifs></acteLegislatif>
    <acteLegislatif xsi:type="Etape_Type"><uid>L17-AN1-50724</uid><codeActe>AN1</codeActe>
      <libelleActe><nomCanonique>1ère lecture (2ème assemblée saisie)</nomCanonique></libelleActe>
      <organeRef>PO717460</organeRef><dateActe xsi:nil="true"/>
      <actesLegislatifs>
        <acteLegislatif xsi:type="DepotInitiative_Type"><uid>L17-AN1-DEPOT-50724</uid><codeActe>AN1-DEPOT</codeActe>
          <libelleActe><nomCanonique>Dépôt</nomCanonique></libelleActe><organeRef>PO717460</organeRef>
          <dateActe>2025-02-21T00:00:00.000+01:00</dateActe><texteAssocie>PRJLANR5L17B1050</texteAssocie></acteLegislatif>
        <acteLegislatif xsi:type="Etape_Type"><uid>L17-AN1-COM-50724</uid><codeActe>AN1-COM</codeActe>
          <libelleActe><nomCanonique>Travaux des commissions</nomCanonique></libelleActe><organeRef>PO717460</organeRef>
          <dateActe xsi:nil="true"/><actesLegislatifs>
          <acteLegislatif xsi:type="NominRapporteurs_Type"><uid>L17-VD2NR</uid><codeActe>AN1-COM-FOND-NOMIN</codeActe>
            <libelleActe><nomCanonique>Nomination de rapporteur</nomCanonique></libelleActe><organeRef>PO419604</organeRef>
            <dateActe>2025-03-12T00:00:00.000+01:00</dateActe>
            <rapporteurs><rapporteur><acteurRef>PA722102</acteurRef><typeRapporteur>rapporteur</typeRapporteur></rapporteur></rapporteurs></acteLegislatif>
          </actesLegislatifs></acteLegislatif>
        <acteLegislatif xsi:type="Decision_Type"><uid>L17-AN1-DEC-50724</uid><codeActe>AN1-DEBATS-DEC</codeActe>
          <libelleActe><nomCanonique>Décision</nomCanonique></libelleActe><organeRef>PO717460</organeRef>
          <dateActe>2025-05-06T00:00:00.000+02:00</dateActe>
          <statutConclusion><fam_code>TSORTF18</fam_code><libelle>modifié</libelle></statutConclusion></acteLegislatif>
      </actesLegislatifs></acteLegislatif>
    <acteLegislatif xsi:type="Etape_Type"><uid>L17-PROM-50724</uid><codeActe>PROM</codeActe>
      <libelleActe><nomCanonique>Promulgation de la loi</nomCanonique></libelleActe>
      <organeRef>PO717136</organeRef><dateActe xsi:nil="true"/>
      <actesLegislatifs>
        <acteLegislatif xsi:type="Promulgation_Type"><uid>L17-VD999PL</uid><codeActe>PROM-PUB</codeActe>
          <libelleActe><nomCanonique>Promulgation d''une loi</nomCanonique></libelleActe><organeRef>PO717136</organeRef>
          <dateActe>2025-07-31T00:00:00.000+02:00</dateActe><actesLegislatifs xsi:nil="true"/>
          <texteLoiRef>PRJLANR5L17BTA0150</texteLoiRef>
          <infoJO><typeJO>JO_LOI_DECRET</typeJO><dateJO>2025-08-01+02:00</dateJO><numJO>177</numJO>
            <referenceNOR>MENX2505055L</referenceNOR></infoJO>
          <codeLoi>2025-732</codeLoi></acteLegislatif>
      </actesLegislatifs></acteLegislatif>
  </actesLegislatifs>
</dossierParlementaire>'),
-- Le même dossier, déjà présent dans le jeu d'une législature antérieure : dédoublonné.
('ci', 16, 'loi/dossiers_legislatifs/Dossiers_Legislatifs', 'x.xml', 'DLR5L17N50724', 'dossierParlementaire',
'<dossierParlementaire xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>DLR5L17N50724</uid><legislature>17</legislature><titreDossier><titre>ancienne version</titre></titreDossier></dossierParlementaire>'),
('ci', 17, 'loi/dossiers_legislatifs/Dossiers_Legislatifs', 'y.xml', 'DLR5L17N51560', 'dossierParlementaire',
'<dossierParlementaire xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>DLR5L17N51560</uid><legislature>17</legislature><titreDossier><titre>Santé au travail</titre><titreChemin>sante_travail</titreChemin><senatChemin/></titreDossier><procedureParlementaire><code>12</code><libelle>Rapport d''information sans mission</libelle></procedureParlementaire><actesLegislatifs/></dossierParlementaire>'),
-- Proposition de résolution européenne devenue résolution de l'AN sans séance (art. 151-7 RAN).
('ci', 17, 'loi/dossiers_legislatifs/Dossiers_Legislatifs', 'r.xml', 'DLR5L17N54253', 'dossierParlementaire',
'<dossierParlementaire xmlns="http://schemas.assemblee-nationale.fr/referentiel" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="DossierResolutionAN"><uid>DLR5L17N54253</uid><legislature>17</legislature><titreDossier><titre>Lutter contre le vol de véhicules et les filières criminelles organisées en Europe</titre><titreChemin>lutter_contre_vol_vehicules</titreChemin><senatChemin xsi:nil="true"/></titreDossier><procedureParlementaire><code>8</code><libelle>Résolution</libelle></procedureParlementaire><actesLegislatifs><acteLegislatif xsi:type="Etape_Type"><uid>L17-ANLUNI-54253</uid><codeActe>ANLUNI</codeActe><libelleActe><nomCanonique>Lecture unique</nomCanonique></libelleActe><organeRef>PO838901</organeRef><dateActe xsi:nil="true"/><actesLegislatifs><acteLegislatif xsi:type="DepotInitiative_Type"><uid>L17-VD231721DI</uid><codeActe>ANLUNI-DEPOT</codeActe><libelleActe><nomCanonique>1er dépôt d''une initiative.</nomCanonique></libelleActe><organeRef>PO838901</organeRef><dateActe>2026-04-29T00:00:00.000+02:00</dateActe><actesLegislatifs xsi:nil="true"/><texteAssocie>PNREANR5L17B2738</texteAssocie></acteLegislatif><acteLegislatif xsi:type="Etape_Type"><uid>L17-ANLUNI-DEBATS-54253</uid><codeActe>ANLUNI-DEBATS</codeActe><libelleActe><nomCanonique>Discussion en séance publique</nomCanonique></libelleActe><organeRef>PO838901</organeRef><dateActe xsi:nil="true"/><actesLegislatifs><acteLegislatif xsi:type="Decision_Type"><uid>L17-VD233557DEC</uid><codeActe>ANLUNI-DEBATS-DEC</codeActe><libelleActe><nomCanonique>Décision</nomCanonique></libelleActe><organeRef>PO838901</organeRef><dateActe>2026-08-26T00:00:00.000+02:00</dateActe><actesLegislatifs xsi:nil="true"/><statutConclusion><fam_code>TSORTF19</fam_code><libelle>considérée comme définitive en application de l''article 151-7 du Règlement</libelle></statutConclusion></acteLegislatif></actesLegislatifs></acteLegislatif></actesLegislatifs></acteLegislatif></actesLegislatifs></dossierParlementaire>'),
('ci', 17, 'loi/dossiers_legislatifs/Dossiers_Legislatifs', 'z.xml', 'PRJLANR5L17B1050', 'document',
'<document xmlns="http://schemas.assemblee-nationale.fr/referentiel" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="texteLoi_Type"><uid>PRJLANR5L17B1050</uid><legislature>17</legislature><cycleDeVie><chrono><dateDepot>2025-02-21T00:00:00.000+01:00</dateDepot></chrono></cycleDeVie><denominationStructurelle>Proposition de loi</denominationStructurelle><titres><titrePrincipal>Proposition de loi, adoptée par le Sénat après engagement de la procédure accélérée, relative à la lutte contre l''antisémitisme</titrePrincipal></titres><dossierRef>DLR5L17N50724</dossierRef><classification><famille><depot><code>TEXTEIMPRIME</code><libelle>Texte imprimé</libelle></depot></famille></classification></document>'),
('ci', 17, 'loi/amendements_div_legis/Amendements', 'a.xml', 'AMANR5L17PO717460B1050P0D1N000001', 'amendement',
'<amendement xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>AMANR5L17PO717460B1050P0D1N000001</uid><legislature>17</legislature><identification><numeroLong>1</numeroLong><prefixeOrganeExamen>AN</prefixeOrganeExamen></identification><texteLegislatifRef>PRJLANR5L17B1050</texteLegislatifRef><signataires><auteur><typeAuteur>Député</typeAuteur><acteurRef>PA794710</acteurRef><groupePolitiqueRef>PO845514</groupePolitiqueRef></auteur><libelle> M.&amp;#160;Dupont</libelle></signataires><pointeurFragmentTexte><division><titre>Article 2</titre><avant_A_Apres>A</avant_A_Apres></division></pointeurFragmentTexte><corps><contenuAuteur><dispositif>&lt;p&gt;&amp;#x00C0;&amp;nbsp;l&amp;#x2019;alin&amp;#x00E9;a&amp;nbsp;5, apr&amp;#x00E8;s le mot&amp;nbsp;:&lt;/p&gt;&lt;p&gt;&amp;#x00AB;&amp;nbsp;fonctions&amp;nbsp;&amp;#x00BB;,&lt;/p&gt;&lt;p&gt;ins&amp;#x00E9;rer les mots&amp;nbsp;:&lt;/p&gt;&lt;p&gt;&amp;#x00AB;&amp;nbsp;puis tous les trois ans&amp;nbsp;&amp;#x00BB;.&lt;/p&gt;</dispositif><exposeSommaire>&lt;p&gt;Formation triennale.&lt;/p&gt;</exposeSommaire></contenuAuteur></corps><cycleDeVie><dateDepot>2025-04-01</dateDepot><etatDesTraitements><etat><code>DI</code><libelle>Discuté</libelle></etat></etatDesTraitements><sort>Rejeté</sort></cycleDeVie></amendement>'),
('ci', 17, 'loi/amendements_div_legis/Amendements', 'a.xml', 'AMANR5L17PO717460B1050P0D1N000002', 'amendement',
'<amendement xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>AMANR5L17PO717460B1050P0D1N000002</uid><legislature>17</legislature><identification><numeroLong>2</numeroLong><numeroOrdreDepot>2</numeroOrdreDepot><prefixeOrganeExamen>AN</prefixeOrganeExamen></identification><texteLegislatifRef>PRJLANR5L17B1050</texteLegislatifRef><amendementParentRef>AMANR5L17PO717460B1050P0D1N000001</amendementParentRef><signataires><auteur><typeAuteur>Député</typeAuteur><acteurRef>PA794710</acteurRef><groupePolitiqueRef>PO845514</groupePolitiqueRef></auteur></signataires><corps><contenuAuteur><dispositif>&lt;p&gt;Substituer aux mots&amp;nbsp;: &amp;#x00AB;&amp;nbsp;trois ans&amp;nbsp;&amp;#x00BB; les mots&amp;nbsp;: &amp;#x00AB;&amp;nbsp;cinq ans&amp;nbsp;&amp;#x00BB;.&lt;/p&gt;</dispositif></contenuAuteur></corps><cycleDeVie><dateDepot>2025-04-02</dateDepot><sort>Adopté</sort></cycleDeVie></amendement>'),
-- Amendement resté « En traitement » : la séance a décidé du texte (6 mai) sans l'examiner.
('ci', 17, 'loi/amendements_div_legis/Amendements', 'a.xml', 'AMANR5L17PO717460B1050P0D1N000003', 'amendement',
'<amendement xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>AMANR5L17PO717460B1050P0D1N000003</uid><legislature>17</legislature><identification><numeroLong>3</numeroLong><numeroOrdreDepot>3</numeroOrdreDepot><prefixeOrganeExamen>AN</prefixeOrganeExamen></identification><texteLegislatifRef>PRJLANR5L17B1050</texteLegislatifRef><signataires><auteur><typeAuteur>Député</typeAuteur><acteurRef>PA794710</acteurRef><groupePolitiqueRef>PO845514</groupePolitiqueRef></auteur></signataires><pointeurFragmentTexte><division><titre>Article 1er</titre><avant_A_Apres>A</avant_A_Apres></division></pointeurFragmentTexte><corps><contenuAuteur><dispositif>&lt;p&gt;Supprimer cet article.&lt;/p&gt;</dispositif></contenuAuteur></corps><cycleDeVie><dateDepot>2025-04-03</dateDepot><etatDesTraitements><etat><code>ET</code><libelle>En traitement</libelle></etat></etatDesTraitements></cycleDeVie></amendement>'),
('ci', 17, 'acteurs', 'acteur.xml', 'PA703518', 'acteur',
'<acteur xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>PA703518</uid><etatCivil><ident><civ>M.</civ><prenom>Laurent</prenom><nom>Lafon</nom></ident></etatCivil></acteur>'),
('ci', 17, 'acteurs', 'acteur.xml', 'PA722102', 'acteur',
'<acteur xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>PA722102</uid><etatCivil><ident><civ>Mme</civ><prenom>Annie</prenom><nom>Vidal</nom></ident></etatCivil></acteur>'),
('ci', 17, 'organes', 'organe.xml', 'PO78718', 'organe',
'<organe xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>PO78718</uid><codeType>SENAT</codeType><libelle>Sénat ( 5ème République )</libelle></organe>'),
('ci', 17, 'acteurs', 'acteur.xml', 'PA794710', 'acteur',
'<acteur xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>PA794710</uid><etatCivil><ident><civ>M.</civ><prenom>Jean</prenom><nom>Dupont</nom><alpha>Dupont</alpha></ident></etatCivil></acteur>'),
('ci', 17, 'organes', 'organe.xml', 'PO845514', 'organe',
'<organe xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>PO845514</uid><codeType>GP</codeType><libelle>Écologiste et Social</libelle><libelleAbrege>EcoS</libelleAbrege><libelleAbrev>EcoS</libelleAbrev></organe>'),
-- 14e législature : mêmes objets, sans espace de noms, et amendement au schéma d'alors.
('ci', 14, 'loi/dossiers_legislatifs/Dossiers_Legislatifs_XIV', 'xiv.xml', 'DLR5L14N28814', 'dossierParlementaire',
('<dossierParlementaire xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="DossierLegislatif_Type"><uid>DLR5L14N28814</uid><legislature>14</legislature><titreDossier><titre>Défibrillateurs dans les établissements recevant du public</titre><titreChemin>defibrillateurs</titreChemin><senatChemin xsi:nil="true"/></titreDossier><procedureParlementaire><code>2</code><libelle>Proposition de loi ordinaire</libelle></procedureParlementaire><actesLegislatifs><acteLegislatif xsi:type="Etape_Type"><uid>L14-AN1-28814</uid><codeActe>AN1</codeActe><libelleActe><nomCanonique>1ère lecture (1ère assemblée saisie)</nomCanonique></libelleActe><organeRef>PO644420</organeRef><dateActe xsi:nil="true"/><actesLegislatifs><acteLegislatif xsi:type="DepotInitiative_Type"><uid>L14-VD159380DI</uid><codeActe>AN1-DEPOT</codeActe><libelleActe><nomCanonique>1er dépôt d''une initiative.</nomCanonique></libelleActe><organeRef>PO644420</organeRef><dateActe>2012-09-26T00:00:00.000+02:00</dateActe><actesLegislatifs xsi:nil="true"/><texteAssocie>PIONANR5L14B0208</texteAssocie></acteLegislatif><acteLegislatif xsi:type="NominRapporteurs_Type"><uid>L14-NOMIN-28814</uid><codeActe>AN1-COM-FOND-NOMIN</codeActe><libelleActe><nomCanonique>Nomination rapporteur</nomCanonique></libelleActe><dateActe>2012-07-04T00:00:00.000+02:00</dateActe></acteLegislatif><acteLegislatif xsi:type="DiscussionSeancePublique_Type"><uid>L14-SEANCE-28814</uid><codeActe>AN1-DEBATS-SEANCE</codeActe><libelleActe><nomCanonique>Discussion en séance publique</nomCanonique></libelleActe><dateActe>' || (current_date + 30)::text || 'T00:00:00.000+01:00</dateActe></acteLegislatif></actesLegislatifs></acteLegislatif></actesLegislatifs></dossierParlementaire>')::xml),
('ci', 14, 'loi/dossiers_legislatifs/Dossiers_Legislatifs_XIV', 'xiv.xml', 'PIONANR5L14B0208', 'document',
'<document xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="texteLoi_Type"><uid>PIONANR5L14B0208</uid><legislature>14</legislature><cycleDeVie><chrono><dateDepot>2012-09-26T00:00:00.000+02:00</dateDepot></chrono></cycleDeVie><denominationStructurelle>Proposition de loi</denominationStructurelle><titres><titrePrincipal>proposition de loi sur les défibrillateurs</titrePrincipal></titres><dossierRef>DLR5L14N28814</dossierRef></document>'),
('ci', 14, 'loi/amendements_legis_XIV', 'xiv-amdt.xml', 'AMANR5L14PO59051B0208P0D1N52', 'amendement',
'<amendement xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><uid>AMANR5L14PO59051B0208P0D1N52</uid><identifiant><legislature>14</legislature><numero>52</numero><saisine><refTexteLegislatif>PIONANR5L14B0208</refTexteLegislatif><organeExamen>PO59051</organeExamen></saisine></identifiant><numeroLong>CL52</numeroLong><etat>Discuté</etat><signataires><auteur><typeAuteur>Depute</typeAuteur><acteurRef>PA267075</acteurRef></auteur></signataires><sort><dateSaisie xsi:nil="true"/><sortEnSeance>Rejeté</sortEnSeance></sort><dateDepot>2013-09-10</dateDepot></amendement>');

-- Scrutins publics AN : l'amendement n° 1 (dossier lu dans l'ordre du jour de la séance, pas
-- dans l'objet), l'ensemble du texte (dossier dans l'objet), un vote solennel sans dossier
-- dans l'objet dans une séance à deux dossiers (dossier lu dans le titre du texte), un
-- scrutin de la 14e législature (listes pour / contre au singulier, sans espace de noms,
-- seuls les dissidents nommés ; dossier lu dans le titre du texte).
INSERT INTO raw_an.document (archive, legislature, dataset, member, uid, tag, xml) VALUES
('ci', 17, 'loi/scrutins/Scrutins', 's1.xml', 'VTANR5L17V100', 'scrutin',
'<scrutin xmlns="http://schemas.assemblee-nationale.fr/referentiel" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><uid>VTANR5L17V100</uid><numero>100</numero><legislature>17</legislature><seanceRef>RUANR5L17S2025IDS1</seanceRef><dateScrutin>2025-05-06</dateScrutin><typeVote><codeTypeVote>SPO</codeTypeVote><libelleTypeVote>scrutin public ordinaire</libelleTypeVote></typeVote><sort><code>rejeté</code></sort><titre>l''amendement n° 1 de M. Dupont à l''article 2 de la proposition de loi relative à la lutte contre l''antisémitisme (première lecture).</titre><objet><libelle>l''amendement n° 1 de M. Dupont à l''article 2 de la proposition de loi relative à la lutte contre l''antisémitisme (première lecture).</libelle><dossierLegislatif xsi:nil="true"/></objet><modePublicationDesVotes>DecompteNominatif</modePublicationDesVotes><syntheseVote><nombreVotants>3</nombreVotants><suffragesExprimes>2</suffragesExprimes><decompte><nonVotants>0</nonVotants><pour>1</pour><contre>1</contre><abstentions>1</abstentions></decompte></syntheseVote><ventilationVotes><organe><groupes><groupe><organeRef>PO845514</organeRef><nombreMembresGroupe>5</nombreMembresGroupe><vote><positionMajoritaire>pour</positionMajoritaire><decompteNominatif><nonVotants/><pours><votant><acteurRef>PA794710</acteurRef><mandatRef>PM1</mandatRef><parDelegation>false</parDelegation></votant></pours><contres><votant><acteurRef>PA794711</acteurRef><parDelegation>true</parDelegation></votant></contres><abstentions><votant><acteurRef>PA794712</acteurRef><parDelegation>false</parDelegation></votant></abstentions></decompteNominatif></vote></groupe></groupes></organe></ventilationVotes><miseAuPoint><pours><votant><acteurRef>PA794711</acteurRef></votant></pours></miseAuPoint></scrutin>'),
('ci', 17, 'loi/scrutins/Scrutins', 's2.xml', 'VTANR5L17V101', 'scrutin',
'<scrutin xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>VTANR5L17V101</uid><numero>101</numero><legislature>17</legislature><seanceRef>RUANR5L17S2025IDS1</seanceRef><dateScrutin>2025-05-06</dateScrutin><typeVote><libelleTypeVote>scrutin public solennel</libelleTypeVote></typeVote><sort><code>adopté</code></sort><objet><libelle>l''ensemble de la proposition de loi relative à la lutte contre l''antisémitisme (première lecture).</libelle><dossierLegislatif><libelle>Antisémitisme</libelle><dossierRef>DLR5L17N50724</dossierRef></dossierLegislatif></objet><modePublicationDesVotes>DecompteNominatif</modePublicationDesVotes><syntheseVote><nombreVotants>1</nombreVotants><suffragesExprimes>1</suffragesExprimes><decompte><pour>1</pour><contre>0</contre><abstentions>0</abstentions></decompte></syntheseVote><ventilationVotes><organe><groupes><groupe><organeRef>PO845514</organeRef><vote><decompteNominatif><pours><votant><acteurRef>PA794710</acteurRef><parDelegation>false</parDelegation></votant></pours></decompteNominatif></vote></groupe></groupes></organe></ventilationVotes></scrutin>'),
('ci', 17, 'loi/scrutins/Scrutins', 's3.xml', 'VTANR5L17V102', 'scrutin',
'<scrutin xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>VTANR5L17V102</uid><numero>102</numero><legislature>17</legislature><seanceRef>RUANR5L17S2025IDS2</seanceRef><dateScrutin>2025-05-13</dateScrutin><typeVote><libelleTypeVote>scrutin public solennel</libelleTypeVote></typeVote><sort><code>adopté</code></sort><objet><libelle>l’ensemble de la proposition de loi relative à la lutte contre l’antisémitisme (lecture définitive).</libelle></objet><modePublicationDesVotes>DecompteNominatif</modePublicationDesVotes><syntheseVote><nombreVotants>1</nombreVotants><suffragesExprimes>1</suffragesExprimes><decompte><pour>1</pour><contre>0</contre><abstentions>0</abstentions></decompte></syntheseVote></scrutin>'),
('ci', 14, 'loi/scrutins/Scrutins_XIV', 'xiv-s.xml', 'VTANR5L14V7', 'scrutin',
'<scrutin><uid>VTANR5L14V7</uid><numero>7</numero><legislature>14</legislature><dateScrutin>2013-09-12</dateScrutin><sort><code>adopté</code></sort><titre>l''article premier de la proposition de loi sur les défibrillateurs</titre><objet><libelle>l''article premier de la proposition de loi sur les défibrillateurs</libelle></objet><modePublicationDesVotes>DecompteDissidentsPositionGroupe</modePublicationDesVotes><syntheseVote><decompte><pour>40</pour><contre>2</contre><abstention>0</abstention></decompte></syntheseVote><ventilationVotes><organe><groupes><groupe><organeRef>PO656006</organeRef><nombreMembresGroupe>42</nombreMembresGroupe><vote><positionMajoritaire>pour</positionMajoritaire><decompteNominatif><nonVotants>0</nonVotants><pour/><contre><votant><acteurRef>PA267075</acteurRef><mandatRef>PM2</mandatRef></votant></contre></decompteNominatif></vote></groupe></groupes></organe></ventilationVotes></scrutin>'),
('ci', 17, 'vp/reunions/Agenda', 'r.xml', 'RUANR5L17S2025IDS1', 'reunion',
'<reunion xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>RUANR5L17S2025IDS1</uid><pointsODJ><pointODJ><uid>RUANR5L17S2025IDS1PT1</uid><objet>Discussion de la proposition de loi</objet><dossiersLegislatifsRefs><dossierRef>DLR5L17N50724</dossierRef></dossiersLegislatifsRefs></pointODJ></pointsODJ></reunion>'),
('ci', 17, 'vp/reunions/Agenda', 'r2.xml', 'RUANR5L17S2025IDS2', 'reunion',
'<reunion xmlns="http://schemas.assemblee-nationale.fr/referentiel"><uid>RUANR5L17S2025IDS2</uid><pointsODJ><pointODJ><uid>P1</uid><dossiersLegislatifsRefs><dossierRef>DLR5L17N50724</dossierRef></dossiersLegislatifsRefs></pointODJ><pointODJ><uid>P2</uid><dossiersLegislatifsRefs><dossierRef>DLR5L17N51560</dossierRef></dossiersLegislatifsRefs></pointODJ></pointsODJ></reunion>');

DELETE FROM raw_dila.document WHERE archive = 'ci';
INSERT INTO raw_dila.document (fonds, path, id, kind, xml, archive) VALUES
('jorf', 'jorf/global/texte/version/JORF/TEXT/00/00/51/99/99/JORFTEXT000051999999.xml', 'JORFTEXT000051999999', 'version',
'<?xml version="1.0" encoding="UTF-8"?><TEXTE_VERSION><META><META_COMMUN><ID>JORFTEXT000051999999</ID><NATURE>LOI</NATURE></META_COMMUN><META_SPEC><META_TEXTE_CHRONICLE><CID>JORFTEXT000051999999</CID><NUM>2025-732</NUM><NOR>MENX2505055L</NOR><DATE_PUBLI>2025-08-01</DATE_PUBLI><DATE_TEXTE>2025-07-31</DATE_TEXTE></META_TEXTE_CHRONICLE><META_TEXTE_VERSION><TITRE>LOI n° 2025-732 du 31 juillet 2025</TITRE><TITREFULL>LOI n° 2025-732 du 31 juillet 2025 relative à la lutte contre l&apos;antisémitisme</TITREFULL></META_TEXTE_VERSION></META_SPEC></META></TEXTE_VERSION>', 'ci'),
('jorf', 'jorf/global/texte/version/JORF/TEXT/00/00/00/54/25/JORFTEXT000000542541.xml', 'JORFTEXT000000542541', 'version',
'<?xml version="1.0" encoding="UTF-8"?><TEXTE_VERSION><META><META_COMMUN><ID>JORFTEXT000000542541</ID><NATURE>LOI</NATURE></META_COMMUN><META_SPEC><META_TEXTE_CHRONICLE><NUM>92-1445</NUM><NOR>EQUX9200143L</NOR><DATE_PUBLI>1993-01-01</DATE_PUBLI><DATE_TEXTE>1992-12-31</DATE_TEXTE></META_TEXTE_CHRONICLE><META_TEXTE_VERSION><TITREFULL>Loi n°92-1445 du 31 décembre 1992</TITREFULL></META_TEXTE_VERSION></META_SPEC></META></TEXTE_VERSION>', 'ci'),
('legi', 'legi/global/code_et_TNC_en_vigueur/TNC_en_vigueur/JORF/TEXT/00/00/51/99/99/JORFTEXT000051999999/texte/version/LEGITEXT000051999998.xml', 'LEGITEXT000051999998', 'version',
'<?xml version="1.0" encoding="UTF-8"?><TEXTE_VERSION><META><META_COMMUN><ID>LEGITEXT000051999998</ID><NATURE>LOI</NATURE></META_COMMUN><META_SPEC><META_TEXTE_CHRONICLE><CID>JORFTEXT000051999999</CID><NUM>2025-732</NUM><NOR>MENX2505055L</NOR></META_TEXTE_CHRONICLE><META_TEXTE_VERSION><TITREFULL>LOI n° 2025-732 du 31 juillet 2025</TITREFULL><ETAT>VIGUEUR</ETAT><DATE_DEBUT>2025-08-02</DATE_DEBUT><DATE_FIN>2999-01-01</DATE_FIN></META_TEXTE_VERSION></META_SPEC></META></TEXTE_VERSION>', 'ci'),
('dole', 'dole/global/JORF/DOLE/00/00/51/99/99/JORFDOLE000051999997.xml', 'JORFDOLE000051999997', 'global',
'<?xml version="1.0" encoding="UTF-8"?><DOSSIER_LEGISLATIF><META><META_COMMUN><ID>JORFDOLE000051999997</ID></META_COMMUN><META_DOSSIER_LEGISLATIF><ID_TEXTE_1>JORFTEXT000051999999</ID_TEXTE_1><TITRE>LOI n° 2025-732 du 31 juillet 2025</TITRE><TYPE>LOI_PUBLIEE</TYPE><DATE_CREATION>2025-08-02</DATE_CREATION><DATE_DERNIERE_MODIFICATION>2025-09-01</DATE_DERNIERE_MODIFICATION><LEGISLATURE><NUMERO>17</NUMERO></LEGISLATURE></META_DOSSIER_LEGISLATIF></META></DOSSIER_LEGISLATIF>', 'ci');

-- Pages des textes amendés, découpées en blocs (`legidata ingest textes-an textes-senat`).
-- AN : l'exposé des motifs cite « Article 2 » avant le dispositif (gardé : le second) ;
-- Sénat : tableau à pastilles, la pastille est un bloc à part avant le texte.
CREATE TABLE IF NOT EXISTS raw_textes.page (
    assemblee text NOT NULL, cle text NOT NULL, url text NOT NULL, archive text NOT NULL,
    blocs integer NOT NULL, PRIMARY KEY (assemblee, cle)
);
CREATE TABLE IF NOT EXISTS raw_textes.bloc (
    assemblee text NOT NULL, cle text NOT NULL, ordre integer NOT NULL, balise text NOT NULL,
    classe text, ident text, pastille text, texte text NOT NULL,
    PRIMARY KEY (assemblee, cle, ordre)
);
DELETE FROM raw_textes.page;
DELETE FROM raw_textes.bloc;
INSERT INTO raw_textes.page VALUES
    ('an', 'PRJLANR5L17B1050', 'https://www.assemblee-nationale.fr/dyn/opendata/PRJLANR5L17B1050.html',
     'textes/an/PRJLANR5L17B1050.html.gz', 16),
    ('senat', 'ppl24-336', 'https://www.senat.fr/leg/ppl24-336.html', 'textes/senat/ppl24-336.html.gz', 14);
INSERT INTO raw_textes.bloc (assemblee, cle, ordre, balise, classe, pastille, texte) VALUES
    ('an', 'PRJLANR5L17B1050', 1, 'p', NULL, NULL, 'EXPOSÉ DES MOTIFS'),
    ('an', 'PRJLANR5L17B1050', 2, 'p', NULL, NULL, 'Article 2'),
    ('an', 'PRJLANR5L17B1050', 3, 'p', NULL, NULL, 'L’article 2 prévoit une formation.'),
    ('an', 'PRJLANR5L17B1050', 4, 'p', NULL, NULL, 'PROJET DE LOI'),
    ('an', 'PRJLANR5L17B1050', 5, 'p', NULL, NULL, 'TITRE IER'),
    ('an', 'PRJLANR5L17B1050', 6, 'p', 'assnat9ArticleNum', NULL, 'Article 1er'),
    ('an', 'PRJLANR5L17B1050', 7, 'p', 'assnatMentionsousarticle', NULL, '(Non modifié)'),
    ('an', 'PRJLANR5L17B1050', 8, 'p', 'assnatLoiTexte', NULL, 'Le code de l’éducation est ainsi modifié :'),
    ('an', 'PRJLANR5L17B1050', 9, 'p', 'assnat9ArticleNum', NULL, 'Article 2'),
    ('an', 'PRJLANR5L17B1050', 10, 'p', 'assnatLoiTexte', NULL, 'I. – Le chapitre II est ainsi modifié :'),
    ('an', 'PRJLANR5L17B1050', 11, 'p', 'assnatLoiTexte', NULL, '1° Au premier alinéa, le mot : « deux » est remplacé par le mot : « trois » ;'),
    ('an', 'PRJLANR5L17B1050', 12, 'p', 'assnatLoiTexte', NULL, '2° Le second alinéa est supprimé ;'),
    ('an', 'PRJLANR5L17B1050', 13, 'p', 'assnatLoiTexte', NULL, '3° Il est ajouté un alinéa ainsi rédigé :'),
    ('an', 'PRJLANR5L17B1050', 14, 'p', 'assnatLoiTexte', NULL, '« Les enseignants suivent une formation continue dans leurs fonctions. »'),
    ('an', 'PRJLANR5L17B1050', 15, 'p', NULL, NULL, '([1]) Note de bas de page.'),
    ('an', 'PRJLANR5L17B1050', 16, 'td', NULL, NULL, '© Assemblée nationale'),
    ('senat', 'ppl24-336', 1, 'li', NULL, NULL, 'Aller au contenu'),
    ('senat', 'ppl24-336', 2, 'p', 'TCNumArticle', NULL, 'Article 3'),
    ('senat', 'ppl24-336', 3, 'p', 'pastille', '1', U&'\F04C'),
    ('senat', 'ppl24-336', 4, 'p', 'TCTexte', NULL, 'Le code de l’éducation est ainsi modifié :'),
    ('senat', 'ppl24-336', 5, 'p', 'pastille', '2', U&'\F04D'),
    ('senat', 'ppl24-336', 6, 'p', 'TCTexte', NULL, '1° L’article L. 111-1 est complété par un alinéa :'),
    ('senat', 'ppl24-336', 7, 'p', 'pastille', '3', U&'\F04E'),
    ('senat', 'ppl24-336', 8, 'p', 'TCTexte', NULL, '« Le directeur peut prendre toute mesure… »'),
    ('senat', 'ppl24-336', 9, 'p', 'pastille', '4', U&'\F04F'),
    ('senat', 'ppl24-336', 10, 'p', 'TCTexte', NULL, '2° Le directeur peut prendre les mesures'),
    ('senat', 'ppl24-336', 11, 'p', 'TCTexte', NULL, 'nécessaires.'),
    ('senat', 'ppl24-336', 12, 'p', 'TCNumArticle', NULL, 'Article 4'),
    ('senat', 'ppl24-336', 13, 'p', 'TCTexte', NULL, '(Supprimé)'),
    ('senat', 'ppl24-336', 14, 'li', NULL, NULL, 'Facebook');
