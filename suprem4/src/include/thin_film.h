#ifndef THIN_FILM_H
#define THIN_FILM_H
/* Enforce at least `layers` element layers across every dielectric film
 * (dbase/thin_film.c). Returns the number of conforming edge bisections. */
extern int thin_film_conform(int layers);
/* Anisotropically layer exposed dielectric films on silicon (e.g., grown
 * masking oxides left 1 element thick under keep.grid) to vertical spacing
 * target_dz_cm without refining silicon horizontally. */
extern int dielectric_layer_conform(double target_dz_cm);
#endif
