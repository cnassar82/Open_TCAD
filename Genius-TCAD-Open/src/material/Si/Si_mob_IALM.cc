/*****************************************************************************/
/*  Inversion and Accumulation Layer Mobility (IALM) model for Silicon       */
/*  Open_TCAD / Genius PMI plugin (2026-12-03)                               */
/*                                                                           */
/*  Combines via Matthiessen's rule:                                         */
/*    1. Klaassen / Philips unified bulk mobility (impurity + carrier-carrier*/
/*       scattering with majority/minority screening and clustering)         */
/*    2. Darwish / Lucent surface acoustic-phonon and surface-roughness      */
/*       scattering with smooth spatial decay exp(-dmin / LCRIT)             */
/*    3. Mujtaba / IALMob interface-charge Coulomb scattering:               */
/*         1/mu_coul = (N_int / D1) * (T/T300)^(-gamma_c)                    */
/*                     / (1 + ((|n|+|p|)/c_scr)^alpha_c)                     */
/*                     * exp(-dmin / L_coul)                                 */
/*    4. High-field parallel velocity saturation (Canali / Lucent)           */
/*                                                                           */
/*  Usage in Genius deck:                                                    */
/*    PMI Region=region_0 Type=Mobility Model=IALM real<NINT>=5e11           */
/*****************************************************************************/

#include "PMI.h"

class GSS_Si_Mob_IALM : public PMIS_Mobility
{
private:
  // Klaassen / Philips unified bulk parameters
  PetscScalar MMNN_UM;
  PetscScalar MMXN_UM;
  PetscScalar NRFN_UM;
  PetscScalar ALPN_UM;
  PetscScalar TETN_UM;
  PetscScalar NRFD_UM;
  PetscScalar CRFD_UM;

  PetscScalar MMNP_UM;
  PetscScalar MMXP_UM;
  PetscScalar NRFP_UM;
  PetscScalar ALPP_UM;
  PetscScalar TETP_UM;
  PetscScalar NRFA_UM;
  PetscScalar CRFA_UM;
  PetscScalar NSC_REF;
  PetscScalar CAR_REF;
  PetscScalar me_over_m0;
  PetscScalar mh_over_m0;
  PetscScalar me_over_mh;

  std::vector<PetscScalar> Pn_temperature_table;
  std::vector<PetscScalar> Pp_temperature_table;

  PetscScalar Gn(PetscScalar P, PetscScalar Tl)
  {
    return 1-0.89233/std::pow(0.41372+P*std::pow(Tl/T300/me_over_m0,0.28227),0.19778)
           +0.005978/std::pow(P*std::pow(T300/Tl*me_over_m0,0.72169),1.80618);
  }

  PetscScalar Gp(PetscScalar P, PetscScalar Tl)
  {
    return 1-0.89233/std::pow(0.41372+P*std::pow(Tl/T300/mh_over_m0,0.28227),0.19778)
           +0.005978/std::pow(P*std::pow(T300/Tl*mh_over_m0,0.72169),1.80618);
  }

  PetscScalar Pn_Limiter_Init(PetscScalar Tl)
  {
    PetscScalar Pmin=0.01, Pmax=1.0;
    do
    {
      PetscScalar length = (Pmax-Pmin);
      PetscScalar P1=Pmin + 0.33*length;
      PetscScalar P2=Pmax - 0.33*length;
      if( Gn(P1, Tl) < Gn(P2, Tl) ) Pmax = P2;
      else Pmin = P1;
    }
    while(Pmax-Pmin>1e-3);
    return 0.5*(Pmin + Pmax);
  }

  PetscScalar Pp_Limiter_Init(PetscScalar Tl)
  {
    PetscScalar Pmin=0.01, Pmax=1.0;
    do
    {
      PetscScalar length = (Pmax-Pmin);
      PetscScalar P1=Pmin + 0.33*length;
      PetscScalar P2=Pmax - 0.33*length;
      if( Gp(P1, Tl) < Gp(P2, Tl) ) Pmax = P2;
      else Pmin = P1;
    }
    while(Pmax-Pmin>1e-3);
    return 0.5*(Pmin + Pmax);
  }

  PetscScalar Pn_Limiter(PetscScalar Tl) const
  {
    int index = static_cast<int>(Tl/(10*K))-1;
    if(index<0) index=0;
    if(index>static_cast<int>(Pn_temperature_table.size())-1) index=static_cast<int>(Pn_temperature_table.size())-1;
    return Pn_temperature_table[index];
  }

  PetscScalar Pp_Limiter(PetscScalar Tl) const
  {
    int index = static_cast<int>(Tl/(10*K))-1;
    if(index<0) index=0;
    if(index>static_cast<int>(Pp_temperature_table.size())-1) index=static_cast<int>(Pp_temperature_table.size())-1;
    return Pp_temperature_table[index];
  }

  PetscScalar T300;
  PetscScalar E1;
  PetscScalar N1;

  // Darwish / Lucent transverse-field surface phonon & roughness parameters
  PetscScalar AN_LUC;
  PetscScalar AP_LUC;
  PetscScalar BN_LUC;
  PetscScalar BP_LUC;
  PetscScalar CN_LUC;
  PetscScalar CP_LUC;
  PetscScalar DN_LUC;
  PetscScalar DP_LUC;
  PetscScalar FN_LUC;
  PetscScalar FP_LUC;
  PetscScalar KN_LUC;
  PetscScalar KP_LUC;
  PetscScalar EXN4_LUC;
  PetscScalar EXP4_LUC;
  PetscScalar EXN9_LUC;
  PetscScalar EXP9_LUC;
  PetscScalar LCRIT;

  // Interface-charge Coulomb scattering parameters (IALMob / Mujtaba)
  PetscScalar NINT;         // shared interface charge density (cm^-2); 0 = off
  PetscScalar NINT_N;       // optional electron-specific override (cm^-2)
  PetscScalar NINT_P;       // optional hole-specific override (cm^-2)
  PetscScalar D1N_COUL;     // electron Coulomb constant (1/(V*s))
  PetscScalar D1P_COUL;     // hole Coulomb constant (1/(V*s))
  PetscScalar CSCRN_COUL;   // electron carrier screening density (cm^-3)
  PetscScalar CSCRP_COUL;   // hole carrier screening density (cm^-3)
  PetscScalar ALPHAC;       // carrier screening exponent
  PetscScalar GAMMAC;       // temperature exponent
  PetscScalar LCOUL;        // interface Coulomb spatial decay length
  PetscScalar ACC_COUL;     // accumulation-layer weight for interface Coulomb scattering (0..1)
  PetscScalar ACC_SR;       // accumulation-layer weight for surface-roughness scattering (0..1)

  // High-field parallel velocity saturation parameters
  PetscScalar BETAN;
  PetscScalar BETAP;
  PetscScalar VSATN0;
  PetscScalar VSATP0;
  PetscScalar VSATN_A;
  PetscScalar VSATP_A;

  // Cached isothermal temperature-dependent factors (populated on first use at a given Tl)
  mutable PetscScalar cached_T;
  mutable PetscScalar tr2_c;
  mutable PetscScalar inv_mu_lat_n, mu1_n, mu2_n, c_gn1, c_gn2, Pl_n, G_min_n, t_kn, vsat_n;
  mutable PetscScalar inv_mu_lat_p, mu1_p, mu2_p, c_gp1, c_gp2, Pl_p, G_min_p, t_kp, vsat_p;
  mutable PetscScalar t_gammac, c_car_n, c_car_p, c_nsc;

  void ensure_T_cache(PetscScalar Tl) const
  {
    if(cached_T == Tl) return;
    cached_T = Tl;
    const PetscScalar tr = Tl / T300;
    const PetscScalar inv_tr = 1.0 / tr;
    tr2_c = tr * tr;
    const PetscScalar sqrt_inv_tr = std::sqrt(inv_tr);

    inv_mu_lat_n = 1.0 / (MMXN_UM * std::pow(tr, -TETN_UM));
    mu1_n = MMXN_UM*MMXN_UM/(MMXN_UM-MMNN_UM) * std::pow(tr, 3.0*ALPN_UM - 1.5);
    mu2_n = MMXN_UM*MMNN_UM/(MMXN_UM-MMNN_UM) * sqrt_inv_tr;
    c_gn1 = std::pow(tr / me_over_m0, 0.28227);
    c_gn2 = std::pow(inv_tr * me_over_m0, 0.72169);
    Pl_n  = Pn_Limiter(Tl);
    G_min_n = 1.0 - 0.89233/std::pow(0.41372 + Pl_n*c_gn1, 0.19778)
                  + 0.005978/std::pow(Pl_n*c_gn2, 1.80618);
    t_kn   = std::pow(tr, -KN_LUC);
    vsat_n = VSATN0 / (1.0 + VSATN_A * std::exp(0.5 * tr));

    inv_mu_lat_p = 1.0 / (MMXP_UM * std::pow(tr, -TETP_UM));
    mu1_p = MMXP_UM*MMXP_UM/(MMXP_UM-MMNP_UM) * std::pow(tr, 3.0*ALPP_UM - 1.5);
    mu2_p = MMXP_UM*MMNP_UM/(MMXP_UM-MMNP_UM) * sqrt_inv_tr;
    c_gp1 = std::pow(tr / mh_over_m0, 0.28227);
    c_gp2 = std::pow(inv_tr * mh_over_m0, 0.72169);
    Pl_p  = Pp_Limiter(Tl);
    G_min_p = 1.0 - 0.89233/std::pow(0.41372 + Pl_p*c_gp1, 0.19778)
                  + 0.005978/std::pow(Pl_p*c_gp2, 1.80618);
    t_kp   = std::pow(tr, -KP_LUC);
    vsat_p = VSATP0 / (1.0 + VSATP_A * std::exp(0.5 * tr));

    t_gammac = (GAMMAC == 1.0) ? inv_tr : std::pow(tr, -GAMMAC);
    c_car_n  = 3.828 / (CAR_REF * me_over_m0);
    c_car_p  = 3.828 / (CAR_REF * mh_over_m0);
    c_nsc    = 2.459 / NSC_REF;
  }

  static inline bool is_const_ad(const AutoDScalar &a)
  {
    const PetscScalar * d = a.getADValue();
    const unsigned int nd = AutoDScalar::numdir;
    for(unsigned int i = 0; i < nd; ++i)
      if(d[i] != 0.0) return false;
    return true;
  }

  static inline PetscScalar sgn_val(PetscScalar x)
  {
    return (x > 0.0) ? 1.0 : ((x < 0.0) ? -1.0 : 0.0);
  }

  // Analytical isothermal 1/mu_philips and its partials wrt (p, n)
  PetscScalar ElecInvMobPhilips_iso(PetscScalar p, PetscScalar n, PetscScalar &dinv_dp, PetscScalar &dinv_dn) const
  {
    const PetscScalar Na  = ReadDopingNa() + N1;
    const PetscScalar Nd  = ReadDopingNd() + N1;
    const PetscScalar rNd = NRFD_UM / Nd;
    const PetscScalar rNa = NRFA_UM / Na;
    const PetscScalar Nds = Nd * (1.0 + 1.0 / (CRFD_UM + rNd*rNd));
    const PetscScalar Nas = Na * (1.0 + 1.0 / (CRFA_UM + rNa*rNa));

    const PetscScalar ap  = std::fabs(p);
    const PetscScalar sp  = sgn_val(p);
    const PetscScalar anp = std::fabs(n + p);
    const PetscScalar snp = sgn_val(n + p);

    const PetscScalar Nsc = Nds + Nas + ap;
    const PetscScalar dNsc_dp = sp;
    const PetscScalar Nsc_23 = std::pow(Nsc, 2.0/3.0);
    const PetscScalar dNsc23_dp = (2.0/3.0) * (Nsc_23 / Nsc) * dNsc_dp;

    const PetscScalar denom = c_nsc * Nsc_23 + c_car_n * anp;
    const PetscScalar inv_denom = 1.0 / denom;
    const PetscScalar P = tr2_c * inv_denom;
    const PetscScalar dP_d_denom = -P * inv_denom;
    const PetscScalar dP_dp = dP_d_denom * (c_nsc * dNsc23_dp + c_car_n * snp);
    const PetscScalar dP_dn = dP_d_denom * (c_car_n * snp);

    const PetscScalar pp1 = std::pow(P, 0.6478);
    const PetscScalar dpp1_dP = 0.6478 * pp1 / P;
    const PetscScalar F_num = 0.7643*pp1 + 2.2999 + 6.5502*me_over_mh;
    const PetscScalar F_den = pp1 + 2.3670 - 0.8552*me_over_mh;
    const PetscScalar inv_Fden = 1.0 / F_den;
    const PetscScalar F = F_num * inv_Fden;
    const PetscScalar dF_dP = (0.7643 - F) * inv_Fden * dpp1_dP;

    PetscScalar G, dG_dP;
    if(P < Pl_n)
    {
      G = G_min_n;
      dG_dP = 0.0;
    }
    else
    {
      const PetscScalar u1 = 0.41372 + P * c_gn1;
      const PetscScalar p1 = std::pow(u1, -0.19778);
      const PetscScalar u2 = P * c_gn2;
      const PetscScalar p2 = std::pow(u2, -1.80618);
      G = 1.0 - 0.89233 * p1 + 0.005978 * p2;
      dG_dP = 0.89233 * 0.19778 * (p1 / u1) * c_gn1 - 0.005978 * 1.80618 * (p2 / u2) * c_gn2;
    }

    const PetscScalar inv_F = 1.0 / F;
    const PetscScalar Nsce = Nds + Nas * G + ap * inv_F;
    const PetscScalar dNsce_dP = Nas * dG_dP - ap * inv_F * inv_F * dF_dP;
    const PetscScalar dNsce_dp = sp * inv_F + dNsce_dP * dP_dp;
    const PetscScalar dNsce_dn = dNsce_dP * dP_dn;

    const PetscScalar pow_a = std::pow(NRFN_UM / Nsc, ALPN_UM);
    const PetscScalar term1 = mu1_n * Nsc * pow_a; // = mu1_n * NRFN^ALPN * Nsc^(1-ALPN)
    const PetscScalar dterm1_dp = term1 * ((1.0 - ALPN_UM) / Nsc) * dNsc_dp;
    const PetscScalar term2 = mu2_n * anp;
    const PetscScalar num = term1 + term2;
    const PetscScalar inv_Nsce = 1.0 / Nsce;
    const PetscScalar mu_scatt = num * inv_Nsce;
    const PetscScalar inv_mus = 1.0 / mu_scatt;
    const PetscScalar inv_mus2 = inv_mus * inv_mus;

    const PetscScalar dmus_dp = (dterm1_dp + mu2_n * snp - mu_scatt * dNsce_dp) * inv_Nsce;
    const PetscScalar dmus_dn = (mu2_n * snp - mu_scatt * dNsce_dn) * inv_Nsce;

    dinv_dp = -inv_mus2 * dmus_dp;
    dinv_dn = -inv_mus2 * dmus_dn;
    return inv_mu_lat_n + inv_mus;
  }

  PetscScalar HoleInvMobPhilips_iso(PetscScalar p, PetscScalar n, PetscScalar &dinv_dp, PetscScalar &dinv_dn) const
  {
    const PetscScalar Na  = ReadDopingNa() + N1;
    const PetscScalar Nd  = ReadDopingNd() + N1;
    const PetscScalar rNd = NRFD_UM / Nd;
    const PetscScalar rNa = NRFA_UM / Na;
    const PetscScalar Nds = Nd * (1.0 + 1.0 / (CRFD_UM + rNd*rNd));
    const PetscScalar Nas = Na * (1.0 + 1.0 / (CRFA_UM + rNa*rNa));

    const PetscScalar an  = std::fabs(n);
    const PetscScalar sn  = sgn_val(n);
    const PetscScalar anp = std::fabs(n + p);
    const PetscScalar snp = sgn_val(n + p);

    const PetscScalar Nsc = Nds + Nas + an;
    const PetscScalar dNsc_dn = sn;
    const PetscScalar Nsc_23 = std::pow(Nsc, 2.0/3.0);
    const PetscScalar dNsc23_dn = (2.0/3.0) * (Nsc_23 / Nsc) * dNsc_dn;

    const PetscScalar denom = c_nsc * Nsc_23 + c_car_p * anp;
    const PetscScalar inv_denom = 1.0 / denom;
    const PetscScalar P = tr2_c * inv_denom;
    const PetscScalar dP_d_denom = -P * inv_denom;
    const PetscScalar dP_dp = dP_d_denom * (c_car_p * snp);
    const PetscScalar dP_dn = dP_d_denom * (c_nsc * dNsc23_dn + c_car_p * snp);

    const PetscScalar pp1 = std::pow(P, 0.6478);
    const PetscScalar dpp1_dP = 0.6478 * pp1 / P;
    const PetscScalar inv_mm = 1.0 / me_over_mh;
    const PetscScalar F_num = 0.7643*pp1 + 2.2999 + 6.5502*inv_mm;
    const PetscScalar F_den = pp1 + 2.3670 - 0.8552*inv_mm;
    const PetscScalar inv_Fden = 1.0 / F_den;
    const PetscScalar F = F_num * inv_Fden;
    const PetscScalar dF_dP = (0.7643 - F) * inv_Fden * dpp1_dP;

    PetscScalar G, dG_dP;
    if(P < Pl_p)
    {
      G = G_min_p;
      dG_dP = 0.0;
    }
    else
    {
      const PetscScalar u1 = 0.41372 + P * c_gp1;
      const PetscScalar p1 = std::pow(u1, -0.19778);
      const PetscScalar u2 = P * c_gp2;
      const PetscScalar p2 = std::pow(u2, -1.80618);
      G = 1.0 - 0.89233 * p1 + 0.005978 * p2;
      dG_dP = 0.89233 * 0.19778 * (p1 / u1) * c_gp1 - 0.005978 * 1.80618 * (p2 / u2) * c_gp2;
    }

    const PetscScalar inv_F = 1.0 / F;
    const PetscScalar Nsce = Nas + Nds * G + an * inv_F;
    const PetscScalar dNsce_dP = Nds * dG_dP - an * inv_F * inv_F * dF_dP;
    const PetscScalar dNsce_dp = dNsce_dP * dP_dp;
    const PetscScalar dNsce_dn = sn * inv_F + dNsce_dP * dP_dn;

    const PetscScalar pow_a = std::pow(NRFP_UM / Nsc, ALPP_UM);
    const PetscScalar term1 = mu1_p * Nsc * pow_a;
    const PetscScalar dterm1_dn = term1 * ((1.0 - ALPP_UM) / Nsc) * dNsc_dn;
    const PetscScalar term2 = mu2_p * anp;
    const PetscScalar num = term1 + term2;
    const PetscScalar inv_Nsce = 1.0 / Nsce;
    const PetscScalar mu_scatt = num * inv_Nsce;
    const PetscScalar inv_mus = 1.0 / mu_scatt;
    const PetscScalar inv_mus2 = inv_mus * inv_mus;

    const PetscScalar dmus_dp = (mu2_p * snp - mu_scatt * dNsce_dp) * inv_Nsce;
    const PetscScalar dmus_dn = (dterm1_dn + mu2_p * snp - mu_scatt * dNsce_dn) * inv_Nsce;

    dinv_dp = -inv_mus2 * dmus_dp;
    dinv_dn = -inv_mus2 * dmus_dn;
    return inv_mu_lat_p + inv_mus;
  }

  PetscScalar ElecInvMobSurface_iso(PetscScalar p, PetscScalar n, PetscScalar Et,
                                    PetscScalar &dinv_dnp, PetscScalar &dinv_dEt) const
  {
    dinv_dnp = 0.0; dinv_dEt = 0.0;
    const PetscScalar f = SurfaceDecay(LCRIT);
    if(f <= 0.0) return 0.0;
    const PetscScalar Na = ReadDopingNa();
    const PetscScalar Nd = ReadDopingNd();
    const PetscScalar N_total = Na + Nd + N1;
    const PetscScalar aEt = std::fabs(Et);
    const PetscScalar sEt = sgn_val(Et);
    const PetscScalar ET  = aEt + E1;
    const PetscScalar c_ac = CN_LUC * std::pow(N_total, EXN4_LUC) * t_kn;
    const PetscScalar ET_m13 = std::pow(ET, -1.0/3.0);
    const PetscScalar mu_ac = BN_LUC / ET + c_ac * ET_m13;
    const PetscScalar dmu_ac_dET = -BN_LUC / (ET * ET) - (1.0/3.0) * c_ac * (ET_m13 / ET);
    const PetscScalar inv_mu_ac = 1.0 / mu_ac;

    const PetscScalar w_sr = (Nd > Na) ? ACC_SR : 1.0;
    PetscScalar inv_mu_sr = 0.0;
    PetscScalar dinv_sr_dET = 0.0;
    PetscScalar dinv_sr_dnp = 0.0;
    if(w_sr != 0.0)
    {
      const PetscScalar ET_ratio = ET / E1;
      if(ET_ratio == 1.0)
      {
        inv_mu_sr = 1.0 / DN_LUC;
        // d(ET_ratio^r)/dET = r / E1, d/dr = log(1) = 0
        PetscScalar r = AN_LUC + FN_LUC * std::fabs(n + p) / std::pow(N_total, EXN9_LUC);
        if(r > 2.62) r = 2.62;
        dinv_sr_dET = inv_mu_sr * (r / E1);
      }
      else
      {
        const PetscScalar inv_N9 = 1.0 / std::pow(N_total, EXN9_LUC);
        PetscScalar r = AN_LUC + FN_LUC * std::fabs(n + p) * inv_N9;
        PetscScalar dr_dnp = FN_LUC * sgn_val(n + p) * inv_N9;
        if(r > 2.62) { r = 2.62; dr_dnp = 0.0; }
        const PetscScalar pow_sr = std::pow(ET_ratio, r);
        inv_mu_sr = pow_sr / DN_LUC;
        dinv_sr_dET = inv_mu_sr * (r / ET);
        if(dr_dnp != 0.0) dinv_sr_dnp = inv_mu_sr * std::log(ET_ratio) * dr_dnp;
      }
    }

    dinv_dnp = f * w_sr * dinv_sr_dnp;
    dinv_dEt = f * (-inv_mu_ac * inv_mu_ac * dmu_ac_dET + w_sr * dinv_sr_dET) * sEt;
    return f * (inv_mu_ac + w_sr * inv_mu_sr);
  }

  PetscScalar HoleInvMobSurface_iso(PetscScalar p, PetscScalar n, PetscScalar Et,
                                    PetscScalar &dinv_dnp, PetscScalar &dinv_dEt) const
  {
    dinv_dnp = 0.0; dinv_dEt = 0.0;
    const PetscScalar f = SurfaceDecay(LCRIT);
    if(f <= 0.0) return 0.0;
    const PetscScalar Na = ReadDopingNa();
    const PetscScalar Nd = ReadDopingNd();
    const PetscScalar N_total = Na + Nd + N1;
    const PetscScalar aEt = std::fabs(Et);
    const PetscScalar sEt = sgn_val(Et);
    const PetscScalar ET  = aEt + E1;
    const PetscScalar c_ac = CP_LUC * std::pow(N_total, EXP4_LUC) * t_kp;
    const PetscScalar ET_m13 = std::pow(ET, -1.0/3.0);
    const PetscScalar mu_ac = BP_LUC / ET + c_ac * ET_m13;
    const PetscScalar dmu_ac_dET = -BP_LUC / (ET * ET) - (1.0/3.0) * c_ac * (ET_m13 / ET);
    const PetscScalar inv_mu_ac = 1.0 / mu_ac;

    const PetscScalar w_sr = (Na > Nd) ? ACC_SR : 1.0;
    PetscScalar inv_mu_sr = 0.0;
    PetscScalar dinv_sr_dET = 0.0;
    PetscScalar dinv_sr_dnp = 0.0;
    if(w_sr != 0.0)
    {
      const PetscScalar ET_ratio = ET / E1;
      if(ET_ratio == 1.0)
      {
        inv_mu_sr = 1.0 / DP_LUC;
        const PetscScalar r = AP_LUC + FP_LUC * std::fabs(n + p) / std::pow(N_total, EXP9_LUC);
        dinv_sr_dET = inv_mu_sr * (r / E1);
      }
      else
      {
        const PetscScalar inv_N9 = 1.0 / std::pow(N_total, EXP9_LUC);
        const PetscScalar r = AP_LUC + FP_LUC * std::fabs(n + p) * inv_N9;
        const PetscScalar dr_dnp = FP_LUC * sgn_val(n + p) * inv_N9;
        const PetscScalar pow_sr = std::pow(ET_ratio, r);
        inv_mu_sr = pow_sr / DP_LUC;
        dinv_sr_dET = inv_mu_sr * (r / ET);
        dinv_sr_dnp = inv_mu_sr * std::log(ET_ratio) * dr_dnp;
      }
    }

    dinv_dnp = f * w_sr * dinv_sr_dnp;
    dinv_dEt = f * (-inv_mu_ac * inv_mu_ac * dmu_ac_dET + w_sr * dinv_sr_dET) * sEt;
    return f * (inv_mu_ac + w_sr * inv_mu_sr);
  }

  PetscScalar ElecInvMobCoulomb_iso(PetscScalar p, PetscScalar n, PetscScalar &dinv_dp, PetscScalar &dinv_dn) const
  {
    dinv_dp = 0.0; dinv_dn = 0.0;
    const PetscScalar nint = (NINT_N > 0.0) ? NINT_N : NINT;
    if(nint <= 0.0) return 0.0;
    const PetscScalar w = (ReadDopingNd() > ReadDopingNa()) ? ACC_COUL : 1.0;
    if(w <= 0.0) return 0.0;
    const PetscScalar f = SurfaceDecay(LCOUL);
    if(f <= 0.0) return 0.0;
    const PetscScalar c = std::fabs(n) + std::fabs(p) + N1;
    const PetscScalar num = w * f * (nint / D1N_COUL) * t_gammac;
    PetscScalar scr, dscr_dc;
    if(ALPHAC == 1.0)
    {
      const PetscScalar inv_cs = 1.0 / CSCRN_COUL;
      scr = 1.0 + c * inv_cs;
      dscr_dc = inv_cs;
    }
    else
    {
      const PetscScalar u = c / CSCRN_COUL;
      const PetscScalar up = std::pow(u, ALPHAC);
      scr = 1.0 + up;
      dscr_dc = ALPHAC * up / c;
    }
    const PetscScalar val = num / scr;
    const PetscScalar dval_dc = -val / scr * dscr_dc;
    dinv_dp = dval_dc * sgn_val(p);
    dinv_dn = dval_dc * sgn_val(n);
    return val;
  }

  PetscScalar HoleInvMobCoulomb_iso(PetscScalar p, PetscScalar n, PetscScalar &dinv_dp, PetscScalar &dinv_dn) const
  {
    dinv_dp = 0.0; dinv_dn = 0.0;
    const PetscScalar nint = (NINT_P > 0.0) ? NINT_P : NINT;
    if(nint <= 0.0) return 0.0;
    const PetscScalar w = (ReadDopingNa() > ReadDopingNd()) ? ACC_COUL : 1.0;
    if(w <= 0.0) return 0.0;
    const PetscScalar f = SurfaceDecay(LCOUL);
    if(f <= 0.0) return 0.0;
    const PetscScalar c = std::fabs(n) + std::fabs(p) + N1;
    const PetscScalar num = w * f * (nint / D1P_COUL) * t_gammac;
    PetscScalar scr, dscr_dc;
    if(ALPHAC == 1.0)
    {
      const PetscScalar inv_cs = 1.0 / CSCRP_COUL;
      scr = 1.0 + c * inv_cs;
      dscr_dc = inv_cs;
    }
    else
    {
      const PetscScalar u = c / CSCRP_COUL;
      const PetscScalar up = std::pow(u, ALPHAC);
      scr = 1.0 + up;
      dscr_dc = ALPHAC * up / c;
    }
    const PetscScalar val = num / scr;
    const PetscScalar dval_dc = -val / scr * dscr_dc;
    dinv_dp = dval_dc * sgn_val(p);
    dinv_dn = dval_dc * sgn_val(n);
    return val;
  }

  static inline AutoDScalar combine_ad4(PetscScalar val,
                                        PetscScalar dp, const AutoDScalar &p,
                                        PetscScalar dn, const AutoDScalar &n,
                                        PetscScalar dEt, const AutoDScalar &Et,
                                        PetscScalar dEp, const AutoDScalar &Ep)
  {
    const unsigned int nd = AutoDScalar::numdir;
    PetscScalar adv[ADTL_NUMBER_DIRECTIONS];
    const PetscScalar * pd  = p.getADValue();
    const PetscScalar * ndv = n.getADValue();
    for(unsigned int i = 0; i < nd; ++i)
      adv[i] = dp * pd[i] + dn * ndv[i];
    if(dEt != 0.0)
    {
      const PetscScalar * Etd = Et.getADValue();
      for(unsigned int i = 0; i < nd; ++i)
        adv[i] += dEt * Etd[i];
    }
    if(dEp != 0.0)
    {
      const PetscScalar * Epd = Ep.getADValue();
      for(unsigned int i = 0; i < nd; ++i)
        adv[i] += dEp * Epd[i];
    }
    return AutoDScalar(val, adv);
  }

  void Mob_IALM_Init()
  {
    cached_T = -1.0;
    MMNN_UM = 5.220000E+01*cm*cm/V/s;
    MMXN_UM = 1.417000E+03*cm*cm/V/s;
    NRFN_UM = 9.680000E+16*std::pow(cm,-3);
    ALPN_UM = 6.800000E-01;
    TETN_UM = 2.285000E+00;
    NRFD_UM = 4.000000E+20*std::pow(cm,-3);
    CRFD_UM = 2.100000E-01;

    MMNP_UM = 4.490000E+01*cm*cm/V/s;
    MMXP_UM = 4.705000E+02*cm*cm/V/s;
    NRFP_UM = 2.230000E+17*std::pow(cm,-3);
    ALPP_UM = 7.190000E-01;
    TETP_UM = 2.247000E+00;
    NRFA_UM = 7.200000E+20*std::pow(cm,-3);
    CRFA_UM = 5.000000E-01;

    NSC_REF = 3.97e13*std::pow(cm,-2);
    CAR_REF = 1.36e20*std::pow(cm,-3);
    me_over_m0 = 1.0;
    mh_over_m0 = 1.258;
    me_over_mh = 1.0/1.258;
    T300       = 300.0*K;
    E1         = 1.0*V/cm;
    N1         = 1e0*std::pow(cm,-3);

    for(PetscScalar T=10*K; T<1000*K; T+=10*K)
    {
      Pn_temperature_table.push_back(Pn_Limiter_Init(T));
      Pp_temperature_table.push_back(Pp_Limiter_Init(T));
    }

    EXN4_LUC = 2.330000E-02;
    EXP4_LUC = 1.190000E-02;
    EXN9_LUC = 7.670000E-02;
    EXP9_LUC = 1.230000E-01;
    AN_LUC   = 2.580000E+00;
    AP_LUC   = 2.180000E+00;
    BN_LUC   = 3.610000E+07*cm/s;
    BP_LUC   = 1.510000E+07*cm/s;
    CN_LUC   = 1.700000E+04*cm*cm/V/s*std::pow(V/cm,PetscScalar(1.0/3.0))*std::pow(cm,3*EXN4_LUC);
    CP_LUC   = 4.180000E+03*cm*cm/V/s*std::pow(V/cm,PetscScalar(1.0/3.0))*std::pow(cm,3*EXP4_LUC);
    // Surface roughness: the published values (Darwish et al. 1997, as in Si_mob_Lucent.cc). Do not fit them to
    // one process: series resistance and lost width look like roughness there. A joint fit to UCB CMOS150, 161
    // and 170 with one charge per process gains nothing over them (2026-12-23).
    DN_LUC   = 3.580000E+18*cm*cm/V/s;
    DP_LUC   = 4.100000E+15*cm*cm/V/s;
    FN_LUC   = 6.850000E-21*std::pow(cm,3*(1-EXN9_LUC));
    FP_LUC   = 7.820000E-21*std::pow(cm,3*(1-EXP9_LUC));
    KN_LUC   = 1.700000E+00;
    KP_LUC   = 9.000000E-01;
    LCRIT    = 100.0*nm;

    // Interface-charge Coulomb scattering. The charge belongs to the process, not to silicon: UCB CMOS150 2e10,
    // CMOS161 2e11, RIT Sub-CMOS 8e11 cm^-2, each from the linear region with the measured series resistance and
    // width (2026-12-23). Set it per process (NINT; nint= on the physics card of a Genius file). The default is for
    // processes without data. The earlier 9.5e11 stood in for resistance and width the decks left out.
    // Needs a 1 nm first silicon row (regrid device).
    NINT       = 2.0e11*std::pow(cm,-2);
    NINT_N     = 0.0*std::pow(cm,-2);
    NINT_P     = 0.0*std::pow(cm,-2);
    D1N_COUL   = 2.0e14/(V*s);
    D1P_COUL   = 1.07e14/(V*s);
    CSCRN_COUL = 1.0e20*std::pow(cm,-3);
    CSCRP_COUL = 1.0e20*std::pow(cm,-3);
    ALPHAC     = 1.0;
    GAMMAC     = 1.0;
    LCOUL      = 3.0*nm;
    // Accumulation-layer weights (majority-carrier side, Nd > Na for electrons / Na > Nd for holes):
    // majority carriers sit deeper than an inversion layer, so interface Coulomb scattering is weighted
    // to 0.25 (matching accumulation-mode SiOG PFET to -1.2 %) and inversion surface roughness is off.
    // Pure inversion MOSFETs (UCB CMOS161, RIT Sub-CMOS) are unaffected.
    ACC_COUL   = 0.25;
    ACC_SR     = 0.0;

    // High-field velocity saturation: published silicon values of Canali et al. (IEEE TED 22, 1045, 1975,
    // Table II; standard in Sentaurus): at 300 K (1 + 0.8*exp(0.5) = 2.319),
    // VSATN0=2.48e7 -> vsat_n = 1.07e7 cm/s (BETAN = 1.109),
    // VSATP0=1.94e7 -> vsat_p = 8.37e6 cm/s (BETAP = 1.213).
    BETAN   = 1.109000E+00;
    BETAP   = 1.213000E+00;
    VSATN0  = 2.480000E7*cm/s;
    VSATN_A = 0.8;
    VSATP0  = 1.940000E7*cm/s;
    VSATP_A = 0.8;

#ifdef __CALIBRATE__
    parameter_map.insert(para_item("MMNN.UM",    PARA("MMNN.UM",    "", "cm*cm/V/s", cm*cm/V/s, &MMNN_UM)) );
    parameter_map.insert(para_item("MMXN.UM",    PARA("MMXN.UM",    "", "cm*cm/V/s", cm*cm/V/s, &MMXN_UM)) );
    parameter_map.insert(para_item("NRFN.UM",    PARA("NRFN.UM",    "", "cm^-3", std::pow(cm,-3), &NRFN_UM)) );
    parameter_map.insert(para_item("ALPN.UM",    PARA("ALPN.UM",    "", "-", 1.0, &ALPN_UM)) );
    parameter_map.insert(para_item("TETN.UM",    PARA("TETN.UM",    "", "-", 1.0, &TETN_UM)) );
    parameter_map.insert(para_item("NRFD.UM",    PARA("NRFD.UM",    "", "cm^-3", std::pow(cm,-3), &NRFD_UM)) );
    parameter_map.insert(para_item("CRFD.UM",    PARA("CRFD.UM",    "", "-", 1.0, &CRFD_UM)) );
    parameter_map.insert(para_item("MMNP.UM",    PARA("MMNP.UM",    "", "cm*cm/V/s", cm*cm/V/s, &MMNP_UM)) );
    parameter_map.insert(para_item("MMXP.UM",    PARA("MMXP.UM",    "", "cm*cm/V/s", cm*cm/V/s, &MMXP_UM)) );
    parameter_map.insert(para_item("NRFP.UM",    PARA("NRFP.UM",    "", "cm^-3", std::pow(cm,-3), &NRFP_UM)) );
    parameter_map.insert(para_item("ALPP.UM",    PARA("ALPP.UM",    "", "-", 1.0, &ALPP_UM)) );
    parameter_map.insert(para_item("TETP.UM",    PARA("TETP.UM",    "", "-", 1.0, &TETP_UM)) );
    parameter_map.insert(para_item("NRFA.UM",    PARA("NRFA.UM",    "", "cm^-3", std::pow(cm,-3), &NRFA_UM)) );
    parameter_map.insert(para_item("CRFA.UM",    PARA("CRFA.UM",    "", "-", 1.0, &CRFA_UM)) );
    parameter_map.insert(para_item("NSC.REF",    PARA("NSC.REF",    "", "cm^-2", std::pow(cm,-2), &NSC_REF)) );
    parameter_map.insert(para_item("CAR.REF",    PARA("CAR.REF",    "", "cm^-3", std::pow(cm,-3), &CAR_REF)) );
    parameter_map.insert(para_item("EXN4.LUC",   PARA("EXN4.LUC",   "", "-", 1.0, &EXN4_LUC)) );
    parameter_map.insert(para_item("EXP4.LUC",   PARA("EXP4.LUC",   "", "-", 1.0, &EXP4_LUC)) );
    parameter_map.insert(para_item("EXN9.LUC",   PARA("EXN9.LUC",   "", "-", 1.0, &EXN9_LUC)) );
    parameter_map.insert(para_item("EXP9.LUC",   PARA("EXP9.LUC",   "", "-", 1.0, &EXP9_LUC)) );
    parameter_map.insert(para_item("AN.LUC",     PARA("AN.LUC",     "", "-", 1.0, &AN_LUC)) );
    parameter_map.insert(para_item("AP.LUC",     PARA("AP.LUC",     "", "-", 1.0, &AP_LUC)) );
    parameter_map.insert(para_item("BN.LUC",     PARA("BN.LUC",     "", "cm/s", cm/s, &BN_LUC)) );
    parameter_map.insert(para_item("BP.LUC",     PARA("BP.LUC",     "", "cm/s", cm/s, &BP_LUC)) );
    parameter_map.insert(para_item("CN.LUC",     PARA("CN.LUC",     "", "cm*cm/V/s*(V/cm)^(1/3)*cm^(3*EXN4)", cm*cm/V/s*std::pow(V/cm,PetscScalar(1.0/3.0))*std::pow(cm,3*EXN4_LUC), &CN_LUC)) );
    parameter_map.insert(para_item("CP.LUC",     PARA("CP.LUC",     "", "cm*cm/V/s*(V/cm)^(1/3)*cm^(3*EXP4)", cm*cm/V/s*std::pow(V/cm,PetscScalar(1.0/3.0))*std::pow(cm,3*EXP4_LUC), &CP_LUC)) );
    parameter_map.insert(para_item("DN.LUC",     PARA("DN.LUC",     "", "cm*cm/V/s", cm*cm/V/s, &DN_LUC)) );
    parameter_map.insert(para_item("DP.LUC",     PARA("DP.LUC",     "", "cm*cm/V/s", cm*cm/V/s, &DP_LUC)) );
    parameter_map.insert(para_item("FN.LUC",     PARA("FN.LUC",     "", "cm^(3*(1-EXN9))", std::pow(cm,3*(1-EXN9_LUC)), &FN_LUC)) );
    parameter_map.insert(para_item("FP.LUC",     PARA("FP.LUC",     "", "cm^(3*(1-EXP9))", std::pow(cm,3*(1-EXP9_LUC)), &FP_LUC)) );
    parameter_map.insert(para_item("KN.LUC",     PARA("KN.LUC",     "", "-", 1.0, &KN_LUC)) );
    parameter_map.insert(para_item("KP.LUC",     PARA("KP.LUC",     "", "-", 1.0, &KP_LUC)) );
    parameter_map.insert(para_item("LCRIT",      PARA("LCRIT",      "", "cm", cm, &LCRIT)) );
    parameter_map.insert(para_item("NINT",       PARA("NINT",       "", "cm^-2", std::pow(cm,-2), &NINT)) );
    parameter_map.insert(para_item("NINT.N",     PARA("NINT.N",     "", "cm^-2", std::pow(cm,-2), &NINT_N)) );
    parameter_map.insert(para_item("NINT.P",     PARA("NINT.P",     "", "cm^-2", std::pow(cm,-2), &NINT_P)) );
    parameter_map.insert(para_item("D1N.COUL",   PARA("D1N.COUL",   "", "1/(V*s)", 1.0/(V*s), &D1N_COUL)) );
    parameter_map.insert(para_item("D1P.COUL",   PARA("D1P.COUL",   "", "1/(V*s)", 1.0/(V*s), &D1P_COUL)) );
    parameter_map.insert(para_item("CSCRN.COUL", PARA("CSCRN.COUL", "", "cm^-3", std::pow(cm,-3), &CSCRN_COUL)) );
    parameter_map.insert(para_item("CSCRP.COUL", PARA("CSCRP.COUL", "", "cm^-3", std::pow(cm,-3), &CSCRP_COUL)) );
    parameter_map.insert(para_item("ALPHAC",     PARA("ALPHAC",     "", "-", 1.0, &ALPHAC)) );
    parameter_map.insert(para_item("GAMMAC",     PARA("GAMMAC",     "", "-", 1.0, &GAMMAC)) );
    parameter_map.insert(para_item("LCOUL",      PARA("LCOUL",      "", "cm", cm, &LCOUL)) );
    parameter_map.insert(para_item("ACC.COUL",   PARA("ACC.COUL",   "", "-", 1.0, &ACC_COUL)) );
    parameter_map.insert(para_item("ACC.SR",     PARA("ACC.SR",     "", "-", 1.0, &ACC_SR)) );
    parameter_map.insert(para_item("BETAN",      PARA("BETAN",      "", "-", 1.0, &BETAN)) );
    parameter_map.insert(para_item("BETAP",      PARA("BETAP",      "", "-", 1.0, &BETAP)) );
    parameter_map.insert(para_item("VSATN0",     PARA("VSATN0",     "", "cm/s", cm/s, &VSATN0)) );
    parameter_map.insert(para_item("VSATP0",     PARA("VSATP0",     "", "cm/s", cm/s, &VSATP0)) );
    parameter_map.insert(para_item("VSATN.A",    PARA("VSATN.A",    "", "-", 1.0, &VSATN_A)) );
    parameter_map.insert(para_item("VSATP.A",    PARA("VSATP.A",    "", "-", 1.0, &VSATP_A)) );
#endif
  }

  PetscScalar SurfaceDecay(PetscScalar l_decay) const
  {
    if(l_decay <= 0.0) return 1.0;
    PetscScalar d = ReadDmin();
    if(d <= 0.0) return 1.0;
    PetscScalar x = d / l_decay;
    if(x > 40.0) return 0.0;
    return std::exp(-x);
  }

  //---------------------------------------------------------------------------
  // Klaassen / Philips unified bulk mobility
  PetscScalar ElecMobPhilips(const PetscScalar &p,const PetscScalar &n,const PetscScalar &Tl) const
  {
    PetscScalar mu_lattice = MMXN_UM*std::pow(Tl/T300,-TETN_UM);
    PetscScalar mu1 = MMXN_UM*MMXN_UM/(MMXN_UM-MMNN_UM)*std::pow(Tl/T300,3*ALPN_UM-1.5);
    PetscScalar mu2 = MMXN_UM*MMNN_UM/(MMXN_UM-MMNN_UM)*sqrt(T300/Tl);
    PetscScalar Na  = ReadDopingNa()+N1;
    PetscScalar Nd  = ReadDopingNd()+N1;
    PetscScalar Nds = Nd*(1.0+1.0/(CRFD_UM+(NRFD_UM/Nd)*(NRFD_UM/Nd)));
    PetscScalar Nas = Na*(1.0+1.0/(CRFA_UM+(NRFA_UM/Na)*(NRFA_UM/Na)));
    PetscScalar Nsc = Nds+Nas+fabs(p);

    PetscScalar P   = 1.0/(2.459/(NSC_REF/std::pow(Nsc,PetscScalar(2.0/3.0)))+3.828*fabs(n+p)/(CAR_REF*me_over_m0))*(Tl/T300)*(Tl/T300);
    PetscScalar pp1 = std::pow(P,PetscScalar(0.6478));
    PetscScalar F   = (0.7643*pp1+2.2999+6.5502*me_over_mh)/(pp1+2.3670-0.8552*me_over_mh);
    PetscScalar Pl  = Pn_Limiter(Tl);
    PetscScalar PG  = std::max(P, Pl);
    PetscScalar G   = 1-0.89233/std::pow(0.41372+PG*std::pow(Tl/T300/me_over_m0,0.28227),0.19778)+0.005978/std::pow(PG*std::pow(T300/Tl*me_over_m0,0.72169),1.80618);
    PetscScalar Nsce = Nds+Nas*G+fabs(p)/F;
    PetscScalar mu_scatt = mu1*(Nsc/Nsce)*std::pow(NRFN_UM/Nsc,ALPN_UM)+mu2*(fabs(n+p)/Nsce);
    return 1.0/(1.0/mu_lattice+1.0/mu_scatt);
  }
  AutoDScalar ElecMobPhilips(const AutoDScalar &p,const AutoDScalar &n,const AutoDScalar &Tl) const
  {
    AutoDScalar mu_lattice = MMXN_UM*adtl::pow(Tl/T300,-TETN_UM);
    AutoDScalar mu1 = MMXN_UM*MMXN_UM/(MMXN_UM-MMNN_UM)*adtl::pow(Tl/T300,3*ALPN_UM-1.5);
    AutoDScalar mu2 = MMXN_UM*MMNN_UM/(MMXN_UM-MMNN_UM)*sqrt(T300/Tl);
    PetscScalar Na  = ReadDopingNa()+N1;
    PetscScalar Nd  = ReadDopingNd()+N1;
    PetscScalar Nds = Nd*(1.0+1.0/(CRFD_UM+(NRFD_UM/Nd)*(NRFD_UM/Nd)));
    PetscScalar Nas = Na*(1.0+1.0/(CRFA_UM+(NRFA_UM/Na)*(NRFA_UM/Na)));
    AutoDScalar Nsc = Nds+Nas+fabs(p);

    AutoDScalar P   = 1.0/(2.459/(NSC_REF/adtl::pow(Nsc,PetscScalar(2.0/3.0)))+3.828*fabs(n+p)/(CAR_REF*me_over_m0))*(Tl/T300)*(Tl/T300);
    AutoDScalar pp1 = adtl::pow(P,PetscScalar(0.6478));
    AutoDScalar F   = (0.7643*pp1+2.2999+6.5502*me_over_mh)/(pp1+2.3670-0.8552*me_over_mh);
    PetscScalar Pl  = Pn_Limiter(Tl.getValue());
    AutoDScalar PG  = P.getValue() < Pl ? AutoDScalar(Pl) : P;
    AutoDScalar G   = 1-0.89233/adtl::pow(0.41372+PG*adtl::pow(Tl/T300/me_over_m0,0.28227),0.19778)+0.005978/adtl::pow(PG*adtl::pow(T300/Tl*me_over_m0,0.72169),1.80618);
    AutoDScalar Nsce = Nds+Nas*G+fabs(p)/F;
    AutoDScalar mu_scatt = mu1*(Nsc/Nsce)*adtl::pow(NRFN_UM/Nsc,ALPN_UM)+mu2*(fabs(n+p)/Nsce);
    return 1.0/(1.0/mu_lattice+1.0/mu_scatt);
  }

  PetscScalar HoleMobPhilips(const PetscScalar &p,const PetscScalar &n,const PetscScalar &Tl) const
  {
    PetscScalar mu_lattice = MMXP_UM*std::pow(Tl/T300,-TETP_UM);
    PetscScalar mu1 = MMXP_UM*MMXP_UM/(MMXP_UM-MMNP_UM)*std::pow(Tl/T300,3*ALPP_UM-1.5);
    PetscScalar mu2 = MMXP_UM*MMNP_UM/(MMXP_UM-MMNP_UM)*sqrt(T300/Tl);
    PetscScalar Na  = ReadDopingNa()+N1;
    PetscScalar Nd  = ReadDopingNd()+N1;
    PetscScalar Nds = Nd*(1.0+1.0/(CRFD_UM+(NRFD_UM/Nd)*(NRFD_UM/Nd)));
    PetscScalar Nas = Na*(1.0+1.0/(CRFA_UM+(NRFA_UM/Na)*(NRFA_UM/Na)));
    PetscScalar Nsc = Nds+Nas+fabs(n);

    PetscScalar P   = 1.0/(2.459/(NSC_REF/std::pow(Nsc,PetscScalar(2.0/3.0)))+3.828*fabs(n+p)/(CAR_REF*mh_over_m0))*(Tl/T300)*(Tl/T300);
    PetscScalar pp1 = std::pow(P,PetscScalar(0.6478));
    PetscScalar F   = (0.7643*pp1+2.2999+6.5502/me_over_mh)/(pp1+2.3670-0.8552/me_over_mh);
    PetscScalar Pl  = Pp_Limiter(Tl);
    PetscScalar PG  = std::max(P, Pl);
    PetscScalar G   = 1-0.89233/std::pow(0.41372+PG*std::pow(Tl/T300/mh_over_m0,0.28227),0.19778)+0.005978/std::pow(PG*std::pow(T300/Tl*mh_over_m0,0.72169),1.80618);
    PetscScalar Nsce = Nas+Nds*G+fabs(n)/F;
    PetscScalar mu_scatt = mu1*(Nsc/Nsce)*std::pow(NRFP_UM/Nsc,ALPP_UM)+mu2*(fabs(n+p)/Nsce);
    return 1.0/(1.0/mu_lattice+1.0/mu_scatt);
  }
  AutoDScalar HoleMobPhilips(const AutoDScalar &p,const AutoDScalar &n,const AutoDScalar &Tl) const
  {
    AutoDScalar mu_lattice = MMXP_UM*adtl::pow(Tl/T300,-TETP_UM);
    AutoDScalar mu1 = MMXP_UM*MMXP_UM/(MMXP_UM-MMNP_UM)*adtl::pow(Tl/T300,3*ALPP_UM-1.5);
    AutoDScalar mu2 = MMXP_UM*MMNP_UM/(MMXP_UM-MMNP_UM)*sqrt(T300/Tl);
    PetscScalar Na  = ReadDopingNa()+N1;
    PetscScalar Nd  = ReadDopingNd()+N1;
    PetscScalar Nds = Nd*(1.0+1.0/(CRFD_UM+(NRFD_UM/Nd)*(NRFD_UM/Nd)));
    PetscScalar Nas = Na*(1.0+1.0/(CRFA_UM+(NRFA_UM/Na)*(NRFA_UM/Na)));
    AutoDScalar Nsc = Nds+Nas+fabs(n);

    AutoDScalar P   = 1.0/(2.459/(NSC_REF/adtl::pow(Nsc,PetscScalar(2.0/3.0)))+3.828*fabs(n+p)/(CAR_REF*mh_over_m0))*(Tl/T300)*(Tl/T300);
    AutoDScalar pp1 = adtl::pow(P,PetscScalar(0.6478));
    AutoDScalar F   = (0.7643*pp1+2.2999+6.5502/me_over_mh)/(pp1+2.3670-0.8552/me_over_mh);
    PetscScalar Pl  = Pp_Limiter(Tl.getValue());
    AutoDScalar PG  = P.getValue() < Pl ? AutoDScalar(Pl) : P;
    AutoDScalar G   = 1-0.89233/adtl::pow(0.41372+PG*adtl::pow(Tl/T300/mh_over_m0,0.28227),0.19778)+0.005978/adtl::pow(PG*adtl::pow(T300/Tl*mh_over_m0,0.72169),1.80618);
    AutoDScalar Nsce = Nas+Nds*G+fabs(n)/F;
    AutoDScalar mu_scatt = mu1*(Nsc/Nsce)*adtl::pow(NRFP_UM/Nsc,ALPP_UM)+mu2*(fabs(n+p)/Nsce);
    return 1.0/(1.0/mu_lattice+1.0/mu_scatt);
  }

  //---------------------------------------------------------------------------
  // Surface acoustic phonon + surface roughness inverse mobility (1/mu_surf)
  PetscScalar ElecInvMobSurface(const PetscScalar &p,const PetscScalar &n,const PetscScalar &Tl,const PetscScalar &Et) const
  {
    PetscScalar f = SurfaceDecay(LCRIT);
    if(f <= 0.0) return 0.0;
    PetscScalar N_total = ReadDopingNa()+ReadDopingNd()+N1;
    PetscScalar ET = fabs(Et)+E1;
    PetscScalar mu_ac = BN_LUC/ET + CN_LUC*std::pow(N_total,EXN4_LUC)*std::pow(Tl/T300,-KN_LUC)*std::pow(ET,PetscScalar(-1.0/3.0));
    PetscScalar r = AN_LUC + FN_LUC*fabs(n+p)/std::pow(N_total,EXN9_LUC);
    if(r > 2.62) r = 2.62;
    PetscScalar mu_sr = DN_LUC*std::pow(ET/E1,-r);
    PetscScalar w_sr = (ReadDopingNd() > ReadDopingNa()) ? ACC_SR : 1.0;
    return f*(1.0/mu_ac + w_sr/mu_sr);
  }
  AutoDScalar ElecInvMobSurface(const AutoDScalar &p,const AutoDScalar &n,const AutoDScalar &Tl,const AutoDScalar &Et) const
  {
    PetscScalar f = SurfaceDecay(LCRIT);
    if(f <= 0.0) return AutoDScalar(0.0);
    PetscScalar N_total = ReadDopingNa()+ReadDopingNd()+N1;
    AutoDScalar ET = fabs(Et)+E1;
    AutoDScalar mu_ac = BN_LUC/ET + CN_LUC*std::pow(N_total,EXN4_LUC)*adtl::pow(Tl/T300,-KN_LUC)*adtl::pow(ET,PetscScalar(-1.0/3.0));
    AutoDScalar r = AN_LUC + FN_LUC*fabs(n+p)/std::pow(N_total,EXN9_LUC);
    if(r > 2.62) r = 2.62;
    AutoDScalar mu_sr = DN_LUC*adtl::pow(ET/E1,-r);
    PetscScalar w_sr = (ReadDopingNd() > ReadDopingNa()) ? ACC_SR : 1.0;
    return f*(1.0/mu_ac + w_sr/mu_sr);
  }

  PetscScalar HoleInvMobSurface(const PetscScalar &p,const PetscScalar &n,const PetscScalar &Tl,const PetscScalar &Et) const
  {
    PetscScalar f = SurfaceDecay(LCRIT);
    if(f <= 0.0) return 0.0;
    PetscScalar N_total = ReadDopingNa()+ReadDopingNd()+N1;
    PetscScalar ET = fabs(Et)+E1;
    PetscScalar mu_ac = BP_LUC/ET + CP_LUC*std::pow(N_total,EXP4_LUC)*std::pow(Tl/T300,-KP_LUC)*std::pow(ET,PetscScalar(-1.0/3.0));
    PetscScalar r = AP_LUC + FP_LUC*fabs(n+p)/std::pow(N_total,EXP9_LUC);
    PetscScalar mu_sr = DP_LUC*std::pow(ET/E1,-r);
    PetscScalar w_sr = (ReadDopingNa() > ReadDopingNd()) ? ACC_SR : 1.0;
    return f*(1.0/mu_ac + w_sr/mu_sr);
  }
  AutoDScalar HoleInvMobSurface(const AutoDScalar &p,const AutoDScalar &n,const AutoDScalar &Tl,const AutoDScalar &Et) const
  {
    PetscScalar f = SurfaceDecay(LCRIT);
    if(f <= 0.0) return AutoDScalar(0.0);
    PetscScalar N_total = ReadDopingNa()+ReadDopingNd()+N1;
    AutoDScalar ET = fabs(Et)+E1;
    AutoDScalar mu_ac = BP_LUC/ET + CP_LUC*std::pow(N_total,EXP4_LUC)*adtl::pow(Tl/T300,-KP_LUC)*adtl::pow(ET,PetscScalar(-1.0/3.0));
    AutoDScalar r = AP_LUC + FP_LUC*fabs(n+p)/std::pow(N_total,EXP9_LUC);
    AutoDScalar mu_sr = DP_LUC*adtl::pow(ET/E1,-r);
    PetscScalar w_sr = (ReadDopingNa() > ReadDopingNd()) ? ACC_SR : 1.0;
    return f*(1.0/mu_ac + w_sr/mu_sr);
  }

  //---------------------------------------------------------------------------
  // Interface-charge Coulomb inverse mobility (1/mu_coul)
  PetscScalar ElecInvMobCoulomb(const PetscScalar &p,const PetscScalar &n,const PetscScalar &Tl) const
  {
    PetscScalar nint = (NINT_N > 0.0) ? NINT_N : NINT;
    if(nint <= 0.0) return 0.0;
    PetscScalar w = (ReadDopingNd() > ReadDopingNa()) ? ACC_COUL : 1.0;
    if(w <= 0.0) return 0.0;
    PetscScalar f = SurfaceDecay(LCOUL);
    if(f <= 0.0) return 0.0;
    PetscScalar c = fabs(n) + fabs(p) + N1;
    PetscScalar scr = 1.0 + std::pow(c/CSCRN_COUL, ALPHAC);
    return w * f * (nint / D1N_COUL) * std::pow(Tl/T300, -GAMMAC) / scr;
  }
  AutoDScalar ElecInvMobCoulomb(const AutoDScalar &p,const AutoDScalar &n,const AutoDScalar &Tl) const
  {
    PetscScalar nint = (NINT_N > 0.0) ? NINT_N : NINT;
    if(nint <= 0.0) return AutoDScalar(0.0);
    PetscScalar w = (ReadDopingNd() > ReadDopingNa()) ? ACC_COUL : 1.0;
    if(w <= 0.0) return AutoDScalar(0.0);
    PetscScalar f = SurfaceDecay(LCOUL);
    if(f <= 0.0) return AutoDScalar(0.0);
    AutoDScalar c = fabs(n) + fabs(p) + N1;
    AutoDScalar scr = 1.0 + adtl::pow(c/CSCRN_COUL, ALPHAC);
    return w * f * (nint / D1N_COUL) * adtl::pow(Tl/T300, -GAMMAC) / scr;
  }

  PetscScalar HoleInvMobCoulomb(const PetscScalar &p,const PetscScalar &n,const PetscScalar &Tl) const
  {
    PetscScalar nint = (NINT_P > 0.0) ? NINT_P : NINT;
    if(nint <= 0.0) return 0.0;
    PetscScalar w = (ReadDopingNa() > ReadDopingNd()) ? ACC_COUL : 1.0;
    if(w <= 0.0) return 0.0;
    PetscScalar f = SurfaceDecay(LCOUL);
    if(f <= 0.0) return 0.0;
    PetscScalar c = fabs(n) + fabs(p) + N1;
    PetscScalar scr = 1.0 + std::pow(c/CSCRP_COUL, ALPHAC);
    return w * f * (nint / D1P_COUL) * std::pow(Tl/T300, -GAMMAC) / scr;
  }
  AutoDScalar HoleInvMobCoulomb(const AutoDScalar &p,const AutoDScalar &n,const AutoDScalar &Tl) const
  {
    PetscScalar nint = (NINT_P > 0.0) ? NINT_P : NINT;
    if(nint <= 0.0) return AutoDScalar(0.0);
    PetscScalar w = (ReadDopingNa() > ReadDopingNd()) ? ACC_COUL : 1.0;
    if(w <= 0.0) return AutoDScalar(0.0);
    PetscScalar f = SurfaceDecay(LCOUL);
    if(f <= 0.0) return AutoDScalar(0.0);
    AutoDScalar c = fabs(n) + fabs(p) + N1;
    AutoDScalar scr = 1.0 + adtl::pow(c/CSCRP_COUL, ALPHAC);
    return w * f * (nint / D1P_COUL) * adtl::pow(Tl/T300, -GAMMAC) / scr;
  }

public:
  PetscScalar ZETAN() { return 1.0; }
  PetscScalar ETAN()  { return 0.5; }
  PetscScalar ZETAP() { return 1.0; }
  PetscScalar ETAP()  { return 0.333; }

  PetscScalar RH_ELEC() { return 1.1; }
  PetscScalar RH_HOLE() { return 0.7; }

  //---------------------------------------------------------------------------
  // Total electron mobility
  PetscScalar ElecMob(const PetscScalar &p, const PetscScalar &n, const PetscScalar &Tl,
                      const PetscScalar &Ep, const PetscScalar &Et, const PetscScalar &Tn) const
  {
    ensure_T_cache(Tl);
    const PetscScalar t = ElecPiezo(), vsat = vsat_n*(1.0 + PI_SATN*t);
    PetscScalar d1, d2, d3, d4, d5, d6;
    const PetscScalar inv_mu0 = ElecInvMobPhilips_iso(p, n, d1, d2)
                              + ElecInvMobSurface_iso(p, n, Et, d3, d4)
                              + ElecInvMobCoulomb_iso(p, n, d5, d6);
    const PetscScalar mu0 = (1.0 + t) / inv_mu0;
    const PetscScalar aEp = std::fabs(Ep);
    if(aEp == 0.0) return mu0;
    const PetscScalar u = 2.0 * mu0 * aEp / vsat;
    if(BETAN == 2.0)
      return 2.0 * mu0 / (1.0 + std::sqrt(1.0 + u * u));
    if(BETAN == 1.0)
      return 2.0 * mu0 / (2.0 + u);
    return 2.0 * mu0 / (1.0 + std::pow(1.0 + std::pow(u, BETAN), 1.0 / BETAN));
  }
  AutoDScalar ElecMob(const AutoDScalar &p, const AutoDScalar &n, const AutoDScalar &Tl,
                      const AutoDScalar &Ep, const AutoDScalar &Et, const AutoDScalar &Tn) const
  {
    if(is_const_ad(Tl))
    {
      ensure_T_cache(Tl.getValue());
      const PetscScalar t = ElecPiezo(), vsat = vsat_n*(1.0 + PI_SATN*t);
      const PetscScalar pv = p.getValue();
      const PetscScalar nv = n.getValue();
      const PetscScalar Etv = Et.getValue();
      const PetscScalar Epv = Ep.getValue();

      PetscScalar dp_ph, dn_ph, dnp_s, dEt_s, dp_c, dn_c;
      const PetscScalar inv_mu0 = ElecInvMobPhilips_iso(pv, nv, dp_ph, dn_ph)
                                + ElecInvMobSurface_iso(pv, nv, Etv, dnp_s, dEt_s)
                                + ElecInvMobCoulomb_iso(pv, nv, dp_c, dn_c);
      const PetscScalar mu0 = (1.0 + t) / inv_mu0;
      const PetscScalar neg_mu02 = -mu0 * mu0 / (1.0 + t);
      const PetscScalar dmu0_dp  = neg_mu02 * (dp_ph + dnp_s + dp_c);
      const PetscScalar dmu0_dn  = neg_mu02 * (dn_ph + dnp_s + dn_c);
      const PetscScalar dmu0_dEt = neg_mu02 * dEt_s;

      const PetscScalar aEp = std::fabs(Epv);
      PetscScalar mu, dmu_dmu0, dmu_dEp;
      if(aEp == 0.0)
      {
        mu = mu0;
        dmu_dmu0 = 1.0;
        dmu_dEp = 0.0;
      }
      else
      {
        const PetscScalar inv_vs = 1.0 / vsat;
        const PetscScalar u = 2.0 * mu0 * aEp * inv_vs;
        PetscScalar g, dg_du; // mu = 2*mu0 / (1 + g)
        if(BETAN == 2.0)
        {
          g = std::sqrt(1.0 + u * u);
          dg_du = u / g;
        }
        else if(BETAN == 1.0)
        {
          g = 1.0 + u;
          dg_du = 1.0;
        }
        else
        {
          const PetscScalar ub = std::pow(u, BETAN);
          const PetscScalar w  = 1.0 + ub;
          g = std::pow(w, 1.0 / BETAN);
          dg_du = (g / w) * (ub / u);
        }
        const PetscScalar inv_1pg = 1.0 / (1.0 + g);
        mu = 2.0 * mu0 * inv_1pg;
        const PetscScalar dmu_dg = -mu * inv_1pg;
        dmu_dmu0 = 2.0 * inv_1pg + dmu_dg * dg_du * (2.0 * aEp * inv_vs);
        dmu_dEp  = dmu_dg * dg_du * (2.0 * mu0 * inv_vs) * sgn_val(Epv);
      }
      return combine_ad4(mu, dmu_dmu0*dmu0_dp, p, dmu_dmu0*dmu0_dn, n,
                         dmu_dmu0*dmu0_dEt, Et, dmu_dEp, Ep);
    }

    const PetscScalar t = ElecPiezo();
    AutoDScalar vsat = (1+PI_SATN*t)*VSATN0/(1+VSATN_A*exp(Tl/(2*T300)));
    AutoDScalar inv_mu0 = 1.0/ElecMobPhilips(p,n,Tl)
                        + ElecInvMobSurface(p,n,Tl,Et)
                        + ElecInvMobCoulomb(p,n,Tl);
    AutoDScalar mu0 = (1+t)/inv_mu0;
    return 2*mu0/(1+adtl::pow(1+adtl::pow(2*mu0*fabs(Ep)/vsat,BETAN),1.0/BETAN));
  }

  //---------------------------------------------------------------------------
  // Total hole mobility
  PetscScalar HoleMob(const PetscScalar &p, const PetscScalar &n, const PetscScalar &Tl,
                      const PetscScalar &Ep, const PetscScalar &Et, const PetscScalar &Tp) const
  {
    ensure_T_cache(Tl);
    const PetscScalar t = HolePiezo(), vsat = vsat_p*(1.0 + PI_SATP*t);
    PetscScalar d1, d2, d3, d4, d5, d6;
    const PetscScalar inv_mu0 = HoleInvMobPhilips_iso(p, n, d1, d2)
                              + HoleInvMobSurface_iso(p, n, Et, d3, d4)
                              + HoleInvMobCoulomb_iso(p, n, d5, d6);
    const PetscScalar mu0 = (1.0 + t) / inv_mu0;
    const PetscScalar aEp = std::fabs(Ep);
    if(aEp == 0.0) return mu0;
    const PetscScalar u = 2.0 * mu0 * aEp / vsat;
    if(BETAP == 1.0)
      return 2.0 * mu0 / (2.0 + u);
    if(BETAP == 2.0)
      return 2.0 * mu0 / (1.0 + std::sqrt(1.0 + u * u));
    return 2.0 * mu0 / (1.0 + std::pow(1.0 + std::pow(u, BETAP), 1.0 / BETAP));
  }
  AutoDScalar HoleMob(const AutoDScalar &p, const AutoDScalar &n, const AutoDScalar &Tl,
                      const AutoDScalar &Ep, const AutoDScalar &Et, const AutoDScalar &Tp) const
  {
    if(is_const_ad(Tl))
    {
      ensure_T_cache(Tl.getValue());
      const PetscScalar t = HolePiezo(), vsat = vsat_p*(1.0 + PI_SATP*t);
      const PetscScalar pv = p.getValue();
      const PetscScalar nv = n.getValue();
      const PetscScalar Etv = Et.getValue();
      const PetscScalar Epv = Ep.getValue();

      PetscScalar dp_ph, dn_ph, dnp_s, dEt_s, dp_c, dn_c;
      const PetscScalar inv_mu0 = HoleInvMobPhilips_iso(pv, nv, dp_ph, dn_ph)
                                + HoleInvMobSurface_iso(pv, nv, Etv, dnp_s, dEt_s)
                                + HoleInvMobCoulomb_iso(pv, nv, dp_c, dn_c);
      const PetscScalar mu0 = (1.0 + t) / inv_mu0;
      const PetscScalar neg_mu02 = -mu0 * mu0 / (1.0 + t);
      const PetscScalar dmu0_dp  = neg_mu02 * (dp_ph + dnp_s + dp_c);
      const PetscScalar dmu0_dn  = neg_mu02 * (dn_ph + dnp_s + dn_c);
      const PetscScalar dmu0_dEt = neg_mu02 * dEt_s;

      const PetscScalar aEp = std::fabs(Epv);
      PetscScalar mu, dmu_dmu0, dmu_dEp;
      if(aEp == 0.0)
      {
        mu = mu0;
        dmu_dmu0 = 1.0;
        dmu_dEp = 0.0;
      }
      else
      {
        const PetscScalar inv_vs = 1.0 / vsat;
        const PetscScalar u = 2.0 * mu0 * aEp * inv_vs;
        PetscScalar g, dg_du;
        if(BETAP == 1.0)
        {
          g = 1.0 + u;
          dg_du = 1.0;
        }
        else if(BETAP == 2.0)
        {
          g = std::sqrt(1.0 + u * u);
          dg_du = u / g;
        }
        else
        {
          const PetscScalar ub = std::pow(u, BETAP);
          const PetscScalar w  = 1.0 + ub;
          g = std::pow(w, 1.0 / BETAP);
          dg_du = (g / w) * (ub / u);
        }
        const PetscScalar inv_1pg = 1.0 / (1.0 + g);
        mu = 2.0 * mu0 * inv_1pg;
        const PetscScalar dmu_dg = -mu * inv_1pg;
        dmu_dmu0 = 2.0 * inv_1pg + dmu_dg * dg_du * (2.0 * aEp * inv_vs);
        dmu_dEp  = dmu_dg * dg_du * (2.0 * mu0 * inv_vs) * sgn_val(Epv);
      }
      return combine_ad4(mu, dmu_dmu0*dmu0_dp, p, dmu_dmu0*dmu0_dn, n,
                         dmu_dmu0*dmu0_dEt, Et, dmu_dEp, Ep);
    }

    const PetscScalar t = HolePiezo();
    AutoDScalar vsat = (1+PI_SATP*t)*VSATP0/(1+VSATP_A*exp(Tl/(2*T300)));
    AutoDScalar inv_mu0 = 1.0/HoleMobPhilips(p,n,Tl)
                        + HoleInvMobSurface(p,n,Tl,Et)
                        + HoleInvMobCoulomb(p,n,Tl);
    AutoDScalar mu0 = (1+t)/inv_mu0;
    return 2*mu0/(1+adtl::pow(1+adtl::pow(2*mu0*fabs(Ep)/vsat,BETAP),1.0/BETAP));
  }

  GSS_Si_Mob_IALM(const PMIS_Environment &env):PMIS_Mobility(env)
  {
    PMI_Info = "Inversion and Accumulation Layer Mobility (IALM) model for Silicon";
    Mob_IALM_Init();
    SiliconPiezo_Init();
  }

  ~GSS_Si_Mob_IALM(){}
};

extern "C"
{
  DLL_EXPORT_DECLARE PMIS_Mobility* PMIS_Si_Mob_IALM (const PMIS_Environment& env)
  {
    return new GSS_Si_Mob_IALM(env);
  }
}
