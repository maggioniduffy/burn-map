// Shapes of the files in data/ that the site reads.

export type SeverityClass = "low" | "moderate_low" | "moderate_high" | "high";

export type Shape = { width_km: number; height_km: number; path: string };

export type FireSummary = {
  slug: string;
  name: string;
  start_date: string;
  idecor_ha: number;
  our_ha: number;
  iou: number;
  main_cover: { label: string; percent: number };
  silhouette: Shape;
  location: { x_km: number; y_km: number; path: string };
};

export type Overview = { province: Shape; fires: FireSummary[] };

export type Corner = [number, number];

export type Locality = { name: string; lon: number; lat: number };

export type Stats = {
  fire: {
    slug: string;
    name: string;
    place: string;
    department: string;
    start_date: string;
    image_dates: { pre: string; post: string };
    main_cover: { label: string; percent: number };
  };
  localities: Locality[];
  thresholds: Record<SeverityClass, { min: number; max: number | null }>;
  classes: { class: SeverityClass; area_ha: number; percent: number }[];
  min_patch_ha: number;
  /** Top left, top right, bottom right, bottom left, as [lon, lat]. */
  image_coordinates: [Corner, Corner, Corner, Corner];
};

export type Published = { ha: number; url: string; source: string; as_of?: string };

export type Validation = {
  our_total_ha: number;
  published: { idecor: Published; conae?: Published };
  shape_vs_idecor: { both_ha: number; only_ours_ha: number; only_idecor_ha: number; iou: number };
  disagreement: {
    only_ours: { ha: number; share_within_40m_of_agreed: number };
    only_idecor: { ha: number; share_within_40m_of_agreed: number };
  };
  firms_viirs_snpp: {
    over_1km_from_our_scar: { count: number };
    in_aoi: { count: number; within_375m: number };
  };
};
