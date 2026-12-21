// Réponses de l'API (cf. legidata_api/app.py).

export type ImportStatus = {
  source: string;
  last_success_at: string | null;
  failed_runs: number;
};

export type Page<T> = { total: number; items: T[] };

// loi : navette entre les chambres, puis promulgation ; résolution : texte d'une seule
// assemblée, ni navette ni promulgation ; autre : contrôle (rapports, missions, motions…).
export type Nature = "loi" | "résolution" | "autre";

export type DossierResume = {
  dossier_id: string;
  titre: string | null;
  type: string | null;
  nature: Nature;
  statut: string;
  legislature: number | null;
  loi_numero: string | null;
  date_debut: string | null;
  date_derniere_etape: string | null;
  date_promulgation: string | null;
};

export type Loi = {
  jorftext_id: string;
  loi_numero: string | null;
  nor: string | null;
  date_texte: string | null;
  date_publication: string | null;
  titre: string | null;
  legitext_id: string | null;
  etat_consolide: string | null;
  dole_id: string | null;
};

export type Etape = {
  etape_id: string;
  source: "an" | "senat";
  code: string | null;
  libelle: string | null;
  assemblee: string | null;
  date_debut: string | null;
  date_fin: string | null;
  date_prevue: string | null;
  statut: string | null;
};

export type Acte = {
  acte_id: string;
  etape_id: string;
  code: string | null;
  libelle: string | null;
  date_acte: string | null;
  organe: string | null;
  statut: string | null;
  texte_numero: string | null;
  rapporteurs: string | null;
};

export type Intervenant = {
  assemblee: string | null;
  role: "auteur" | "cosignataire" | "rapporteur" | "rapporteur pour avis";
  civilite: string | null;
  nom: string;
  qualite: string | null;
  fonction: string | null;
  document: string | null;
};

export type CompteAmendements = { assemblee: string; sort: string | null; n: number };

export type Dossier = DossierResume & {
  dossier_an_uid: string | null;
  senat_signet: string | null;
  lien_an_senat: string | null;
  intitule: string | null;
  procedure_an: string | null;
  initiative: "gouvernement" | "parlementaire" | null;
  assemblee_depot: string | null;
  date_procedure_acceleree: string | null;
  loi_nor: string | null;
  jorftext_id: string | null;
  senat_url: string | null;
  an_url: string | null;
  date_prevue: string | null;
  loi: Loi | null;
  etapes: Etape[];
  actes: Acte[];
  intervenants: Intervenant[];
  amendements: CompteAmendements[];
  scrutins: CompteScrutins[];
};

export type Amendement = {
  amendement_id: string;
  dossier_id: string | null;
  assemblee: string;
  numero: string | null;
  organe_examen: string | null;
  date_depot: string | null;
  sort: string | null;
  auteur: string | null;
  groupe: string | null;
  division: string | null;
  parent_id: string | null;
};

export type Operation = {
  type: "remplace" | "insere" | "supprime" | "redige" | "credits" | "autre";
  cible: string | null;
  position: "après" | "avant" | "fin" | null;
  ancre: string | null;
  avant: string | null;
  apres: string | null;
};

export type AmendementDetail = Amendement & {
  date_sort: string | null;
  auteur_type: string | null;
  signataires: string | null;
  groupe_libelle: string | null;
  position: string | null;
  alinea: number | null;
  avis_commission: string | null;
  avis_gouvernement: string | null;
  dispositif: string | null;
  expose: string | null;
  url: string | null;
  operations: Operation[];
  texte: ArticleAmende | null;
  dossier: { dossier_id: string; titre: string | null } | null;
  scrutins: ScrutinResume[];
  parent: Amendement | null;
  sous_amendements: Amendement[];
  precedent: string | null;
  suivant: string | null;
};

export type StatsAmendements = {
  total: number;
  adoptes: number;
  sorts: CompteAmendements[];
  groupes: { assemblee: string; groupe: string | null; n: number; adoptes: number }[];
  divisions: { division: string | null; n: number; adoptes: number; premier: number | null }[];
  auteurs: { assemblee: string; auteur: string | null; groupe: string | null; n: number; adoptes: number }[];
  semaines: { semaine: string; assemblee: string; n: number }[];
  organes: { assemblee: string; organe_examen: string | null; n: number }[];
};

export type Stats = {
  dossiers: number;
  lois: number;
  amendements: number;
  statuts: { statut: string; n: number }[];
  natures: { nature: Nature; n: number }[];
  amendements_par_annee: { annee: number; assemblee: string; n: number; adoptes: number }[];
};

// Article visé, alinéa par alinéa : avant null = alinéa ajouté, apres null = supprimé.
export type LigneArticle = { numero: number | null; avant: string | null; apres: string | null };

export type ArticleAmende = {
  article: string;
  url: string | null;
  lignes: LigneArticle[];
  appliquees: number;
  non_appliquees: number;
};

export type ObjetScrutin = "amendement" | "ensemble" | "article" | "motion" | "autre";

export type CompteScrutins = { assemblee: string; objet_type: ObjetScrutin; n: number };

export type ScrutinResume = {
  scrutin_id: string;
  assemblee: string;
  numero: number | null;
  date_scrutin: string | null;
  titre: string | null;
  type_vote: string | null;
  objet_type: ObjetScrutin;
  sort: string | null;
  pour: number | null;
  contre: number | null;
  abstentions: number | null;
  url: string | null;
};

export type Vote = {
  elu_id: string;
  elu: string | null;
  groupe: string | null;
  position: string | null;
  par_delegation: boolean;
  mention: string | null;
};

export type GroupeVote = {
  groupe: string | null;
  pour: number;
  contre: number;
  abstention: number;
  non_votant: number;
  membres: number | null;
  position_majoritaire: string | null;
};

export type Scrutin = ScrutinResume & {
  legislature: number | null;
  session_annee: number | null;
  mode: "nominatif" | "dissidents" | null;
  votants: number | null;
  exprimes: number | null;
  dossier: { dossier_id: string; titre: string | null } | null;
  amendements: Amendement[];
  groupes: GroupeVote[];
  votes: Vote[];
};

// Version officielle du texte d'un dossier (« tag » de la navette).
export type TexteVersion = {
  version_id: string;
  rang: number;
  parent_version_id: string | null;
  assemblee: "AN" | "Sénat" | "JO";
  lecture: string | null;
  nature: "déposé" | "transmis" | "commission" | "adopté" | "promulgué";
  statut: string | null;
  texte_uid: string;
  texte_cle: string | null;
  date_version: string | null;
  url: string | null;
  archive: boolean;
  amendements: number;
  adoptes: number;
};
