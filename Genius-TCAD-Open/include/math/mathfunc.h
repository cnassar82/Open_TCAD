#ifndef __mathfunc_h__
#define __mathfunc_h__


#include "brkpnts.h"

#ifdef HAVE_GSL
#include <gsl/gsl_sf_fermi_dirac.h>
#endif

#ifdef LINUX
#include <fenv.h>
#endif

#include "adolc.h"
using namespace adtl;

/* define the constant */
const double PI     = 3.14159265358979323846;
const double SQRTPI = 1.772453850905516;
const double LOG10e = 0.434294481903251827651;
const double LOGe10 = 2.30258509299404568402;
const double VerySmallNumericValue = 1.0e-30;
const double VeryLargeNumericValue = 1.0e30;
const double MaximumExponent = 76.0;
const double MinimumLogarithmArgument = 1.0e-40;
const double MinimumExponent = 1.0e-5;


inline double Erfc(double x)
{
   // Compute the complementary error function erfc(x).
   // Erfc(x) = (2/sqrt(pi)) Integral(exp(-t^2))dt between x and infinity
  //
   //--- Nve 14-nov-1998 UU-SAP Utrecht

   // The parameters of the Chebyshev fit
  const double a1 = -1.26551223,   a2 = 1.00002368,
  a3 =  0.37409196,   a4 = 0.09678418,
  a5 = -0.18628806,   a6 = 0.27886807,
  a7 = -1.13520398,   a8 = 1.48851587,
  a9 = -0.82215223,  a10 = 0.17087277;

  double v = 1; // The return value
  double z = fabs(x);

  if (z <= 0) return v; // erfc(0)=1

  double t = 1/(1+0.5*z);

  v = t*exp((-z*z) +a1+t*(a2+t*(a3+t*(a4+t*(a5+t*(a6+t*(a7+t*(a8+t*(a9+t*a10)))))))));

  if (x < 0) v = 2-v; // erfc(-x)=2-erfc(x)

  return v;
}


inline double Erf(double x)
{ return 1-Erfc(x); }


/* ----------------------------------------------------------------------------
 * NOTE:  the range limits for the Bernoulli and Aux functions were generated
 *        by the "brkpnts" program and stored in brkpnts.h.
 * --------------------------------------------------------------------------*/

/* ----------------------------------------------------------------------------
 * bern:  This function returns the Bernoulli function of the argument.  To
 * avoid under and overflows this function is defined by equivalent or approx-
 * imate functions depending upon the value of the argument.
 *
 *                                        x
 *                              B(x) = -------
 *                                     e^x - 1
 *
 */
inline double bern ( double x )
{
  double y;

  if (x <= BP0_BERN)
  { return(-x); }
  else if (x <  BP1_BERN)
  { return(x / (exp(x) - 1.0)); }
  else if (x <= BP2_BERN)
  { return(1.0 - x/2.0 * (1.0 - x/6.0 * (1.0 - x*x/60.0))); }
  else if (x <  BP3_BERN)
  { y = exp(-x);   return((x * y) / (1.0 - y)); }
  else if (x <  BP4_BERN)
  { return(x * exp(-x)); }
  else { return 0; }

} /* bern */

inline AutoDScalar bern ( const AutoDScalar &x )
{
  AutoDScalar y;

  if (x <= BP0_BERN)
  { return(-x); }
  else if (x <  BP1_BERN)
  { return(x / (exp(x) - 1.0)); }
  else if (x <= BP2_BERN)
  { return(1.0 - x/2.0 * (1.0 - x/6.0 * (1.0 - x*x/60.0))); }
  else if (x <  BP3_BERN)
  { y = exp(-x);   return((x * y) / (1.0 - y)); }
  else if (x <  BP4_BERN)
  { return(x * exp(-x)); }
  else { return 0; }

} /* bern */


/* ----------------------------------------------------------------------------
 * pd1bern:  This function returns the total derivative of the Bernoulli
 * function with respect to the argument.  To avoid under and overflows this
 * function is defined by equivalent or approximate functions depending upon
 * the value of the argument.
 *
 *                         d        (1-x)*e^x - 1
 *                         --B(x) = -------------
 *                         dx        (e^x - 1)^2
 */
inline double pd1bern ( double x )
{
  double y, z;

  if (x <= BP0_DBERN)
  { return(-1.0); }
  else if (x <= BP1_DBERN)
  { return((1.0 - x)*exp(x) - 1.0); }
  else if (x <  BP2_DBERN)
  { y = exp(x); z = y - 1.0; return(((1.0 - x)*y - 1.0)/(z*z)); }
  else if (x <= BP3_DBERN)
  { return(-0.5 + x/6.0 * (1.0 - x*x/30.0)); }
  else if (x <  BP4_DBERN)
  { y = exp(-x); z = 1 - y;  return(((1.0 - x)*y - y*y )/(z*z)); }
  else if (x <  BP5_DBERN)
  { y = exp(-x); return((1.0 - x)*y - y*y); }
  else { return(0.0); }

} /* pd1bern */


/* ----------------------------------------------------------------------------
 * aux1:  This function returns the aux1 function.  To avoid under and over-
 * flows this function is defined by equivalent or approximate functions
 * depending upon the value of the argument.
 *
 *                                       x
 *                         Aux1(x) =  -------
 *                                    sinh(x)
 */
inline double aux1 ( double x )
{
  double y=x;
  if      (x < -BP0_MISC) y = -BP0_MISC;
  else if (x >  BP0_MISC) y =  BP0_MISC;

  if (y <= BP0_AUX1)
  { return(y / sinh(y)); }
  else if (y <= BP1_AUX1)
  { return(1 - y*y/6.0*(1.0 - 7.0*y*y/60.0)); }
  else { return(y / sinh(y)); }
} /* aux1 */


/* ----------------------------------------------------------------------------
 * pd1aux1:  This function returns the total derivative of the aux1 function.
 * To avoid under and overflows this function is defined by equivalent or
 * approximate functions depending upon the value of the argument.
 *
 *		      d		  sinh(x) - x*cosh(x)
 *		      --Aux1(x) = -------------------
 *		      dx	      (sinh(x))^2
 */
inline double pd1aux1 ( double x )
{
  double y=x;
  double z;
  if      (x < -BP0_MISC) y = -BP0_MISC;
  else if (x >  BP0_MISC) y =  BP0_MISC;

  if (y <= BP4_DAUX1)
  { return 0.0; }
  else if (y <= BP2_DAUX1)
  { return -(1+y)*exp(y); }
  else if (y <= BP0_DAUX1)
  { z = sinh(y); return((z - y*cosh(y))/(z*z)); }
  else if (y <= BP1_DAUX1)
  { return(-y/3.0*(1.0 - 7.0*y*y/30.0)); }
  else if (y <= BP3_DAUX1)
  { z = sinh(y); return((z - y*cosh(y))/(z*z)); }
  else if (y <= BP5_DAUX1)
  { return (1-y)*exp(-y); }
  else
  { return 0.0; }

} /* pd1aux1 */



inline AutoDScalar aux1 ( const AutoDScalar &x )
{
  AutoDScalar y;
  double td = pd1aux1(x.getValue());
  y = td * x;
  y.setValue(aux1(x.getValue()));
  return y;
} /* aux1 */



/* ----------------------------------------------------------------------------
 * aux2:  This function returns the aux2 function.  To avoid under and over-
 * flows this function is defined by equivalent or approximate functions
 * depending upon the value of the argument.
 *
 *                                           1
 *                              Aux2(x) = -------
 *                                        1 + e^x
 */
inline double aux2 ( double x )
{
  if (x <= BP0_AUX2)
  { return(1.0); }
  else if (x <= BP1_AUX2)
  { return(1.0 / (1.0 + exp(x))); }
  else if (x <= BP2_AUX2)
  { return(exp(-x)); }
  else { return(0.0); }

} /* aux2 */



/* ----------------------------------------------------------------------------
 * pd1aux2:  This function returns the total derivative of the aux2 function.
 * To avoid under and overflows this function is defined by equivalent or
 * approximate functions depending upon the value of the argument.
 *
 *                         d             - e^x
 *                         --Aux2(x) = -----------
 *                         dx          (1 + e^x)^2
 */
inline double pd1aux2 ( double x )
{
  double y,z;

  if (x <= BP0_DAUX2)
  { return(0.0); }
  else if (x <= BP1_DAUX2)
  { return(-exp(x)); }
  else if (x <= BP2_DAUX2)
  { y = exp(x); z = y + 1.0; return(-y/(z*z)); }
  else if (x <= BP3_DAUX2)
  { return(-exp(-x)); }
  else { return(0.0); }

} /* pd1aux2 */


inline AutoDScalar aux2 ( const AutoDScalar &x )
{
  AutoDScalar y = x;
  double td = pd1aux2(x.getValue());
  y = td * x;
  y.setValue(aux2(x.getValue()));
  return y;
} /* aux2 */


/* ----------------------------------------------------------------------------
 * pd1erf:  This function returns the derivative of the error function with
 * respect to the first variable.
 */
inline double pd1erf ( double x )
{
  return 2.0 / sqrt(PI) * exp(-x*x);
}


/* ----------------------------------------------------------------------------
 * fermi_half:  This function returns value of 1/2 order Fermi-Dirac Integral
 */
inline double fermi_half(double x)
{
  /* use an analytic expression. The result achieves within 0.4% error in all ranges.*/
  if(x<-4.5)
  {
    //for small arguments, fhfp and exp are almost identical.
    return 1.0/exp(-x);
  }
  else if(x<0.0)
  {
    double v = std::pow(x,4) + 50 + 33.6*x*(1-0.68*exp(-0.17*(x+1)*(x+1)));
    double p = 1.329340388179*std::pow(v,double(-0.375));
    return 1.0/(exp(-x) + p);
  }
  else
  {
    double v = std::pow(x,4) + 50 + 33.6*x*(1-0.68*exp(-0.17*(x+1)*(x+1)));
    double p = 1.329340388179*std::pow(v,double(-0.375));
    return 1.0/(1.0/exp(x) + p);
  }
}


inline AutoDScalar fermi_half(const AutoDScalar &x)
{
  /* use an analytic expression. The result achieves within 0.4% error in all ranges.*/
  if(x<-4.5)
  {
    //for small arguments, fhfp and exp are almost identical.
    return 1.0/exp(-x);
  }
  else if(x<0.0)
  {
    AutoDScalar v = adtl::pow(x,4) + 50 + 33.6*x*(1-0.68*exp(-0.17*(x+1)*(x+1)));
    AutoDScalar p = 1.329340388179*adtl::pow(v,double(-0.375));
    return 1.0/(exp(-x) + p);
  }
  else
  {
    AutoDScalar v = adtl::pow(x,4) + 50 + 33.6*x*(1-0.68*exp(-0.17*(x+1)*(x+1)));
    AutoDScalar p = 1.329340388179*adtl::pow(v,double(-0.375));
    return 1.0/(1.0/exp(x) + p);
  }
}


/*-----------------------------------------------------------------------
 *
 *     fhfm evaluates the fermi-dirac integral of minus one-half order
 *     f-1/2(x) from x
 */
inline double fermi_mhalf(double x)
{
/*     the formulae used are after j.s. blakemore, ''semiconductor
 *     statistics,'' new york: pergamon press, appendix c, 1962, for
 *     x greater than or equal to 5.5; when x is less than 5.5,
 *     f-1/2=1/(1/f+a+2*b*f+3*c*f*f+4*d*f*f*f) where f=f1/2 and it
 *     is the derivative of approximate form of f1/2 (see function
 *     fermi_half)
 *     the maximum relative error is about 1.2%
 */
  double a=3.53553e-1,b=4.95009e-3,c=1.48386e-4,d=4.42563e-6;
  if(x<-4.5)
  {
    //for small argument, fhfm1 and exp are almost identical.
    return exp(x);
  }
  else
  {
    if(x<5.5)
    {
      double f=fermi_half(x);
      return f/(1.0+f*(a+f*(-2.0*b+f*(3*c-4*d*f))));
    }
    else
      return 2.0*x/(SQRTPI*std::pow((x*x+0.6),double(0.25)));
  }
}


/* ----------------------------------------------------------------------------
 * fermi_half:  AD version of fermi_half
 */

/*
inline AutoDScalar fermi_half(const AutoDScalar &x)
{
    AutoDScalar tmp;
    tmp.setValue(fermi_half(x.getValue()));
    for (unsigned int i=0; i<AutoDScalar::numdir; ++i)
      tmp.setADValue(i, fermi_mhalf(x.getValue())*x.getADValue(i) );
    return tmp;
}
*/

/* ----------------------------------------------------------------------------
 * neutral_fermi_level:  (Ef-Ec)/kT of a charge-neutral semiconductor with Fermi statistics,
 *     Nc*F(eta) - Nv*F(-eta-gap) = N,  gap = (Ec-Ev)/kT
 * for ohmic contacts: it depends on the doping and the bands only, not on the voltages.
 */
inline double neutral_fermi_level(double N, double Nc, double Nv, double gap)
{
  // Boltzmann solution, and a bracket around it (degenerate levels lie further out)
  const double ni = std::sqrt(Nc*Nv)*std::exp(-0.5*gap);
  const double target = std::asinh(0.5*N/ni);
  double eta = target + std::log(ni/Nc);
  double lo = eta-1.0, hi = eta+1.0;
  for(double w=1.0; w<1e6 && Nc*fermi_half(lo)-Nv*fermi_half(-lo-gap) > N; w*=2) lo -= w;
  for(double w=1.0; w<1e6 && Nc*fermi_half(hi)-Nv*fermi_half(-hi-gap) < N; w*=2) hi += w;
  // Newton on the nearly linear asinh of the charge, inside the bracket
  for(int i=0; i<200 && hi-lo > 1e-15*(1.0+std::abs(eta)); ++i)
  {
    const double q = 0.5*(Nc*fermi_half(eta) - Nv*fermi_half(-eta-gap))/ni;
    const double r = std::asinh(q) - target;
    if(r > 0.0) hi = eta; else lo = eta;
    const double slope = 0.5*(Nc*fermi_mhalf(eta) + Nv*fermi_mhalf(-eta-gap))/ni/std::sqrt(1.0+q*q);
    double next = eta - r/slope;
    if(!(next > lo && next < hi)) next = 0.5*(lo+hi);
    if(std::abs(next-eta) <= 1e-15*(1.0+std::abs(eta))) break;
    eta = next;
  }
  return eta;
}

/* ----------------------------------------------------------------------------
 * neutral_fermi_level:  AD version, by differentiating the neutrality condition
 */
inline AutoDScalar neutral_fermi_level(double N, const AutoDScalar &Nc, const AutoDScalar &Nv, const AutoDScalar &gap)
{
  const double eta = neutral_fermi_level(N, Nc.getValue(), Nv.getValue(), gap.getValue());
  AutoDScalar en(eta);                      en.setADValue(0, 1.0);
  AutoDScalar ep(-eta-gap.getValue());      ep.setADValue(0, 1.0);
  const double slope = Nc.getValue()*fermi_half(en).getADValue(0) + Nv.getValue()*fermi_half(ep).getADValue(0);
  AutoDScalar charge = Nc*fermi_half(eta) - Nv*fermi_half(-eta-gap);
  AutoDScalar level = -charge/slope;        // d(eta) = -d(charge)/slope at fixed doping
  level.setValue(eta);
  return level;
}

/*-----------------------------------------------------------------------
 *
 *     fhfm2 evaluates the fermi-dirac integral of minus one-half order
 *     f-1/2(eta) from x=f1/2
 *     when x<10, the formula
 *       f-1/2=1/(1/x+a+2*b*x+3*c*x*x+4*d*x*x*x), where x=f1/2,
 *     is used.
 *     when x>=10, first from x=f1/2(eta) to evaluate eta by
 *       eta=sqrt((3/4/sqrt(pi)*x)**(4/3)-pi*pi/6),
 *     then to evaluate f-1/2 using
 *       f-1/2 = 2*eta/sqrt(pi)/(eta*eta+0.6)**(1/4)
 *     the maximum relative error is about 1.2%
 */
inline double fermi_mhalf_f(double x)
{
  double a=3.53553e-1,b=4.95009e-3,c=1.48386e-4,d=4.42563e-6;
  if(x<1.0e1)
    return x/(1.e0+x*(a+x*(-2.e0*b+x*(3.e0*c-4.e0*d*x))));
  else
  {
    double eta=sqrt(std::pow(0.75e0*SQRTPI*x,double(4.e0/3.e0))-PI*PI/6.e0);
    return 2.e0*eta/(SQRTPI*std::pow(eta*eta+0.6e0,double(0.25e0)));
  }
}



/* ----------------------------------------------------------------------------
 * inv_fermi_half:  This function returns inverse value of Fermi-Dirac Integral
 */
inline double inv_fermi_half(double x)
{
  if(x<8.463)
    return log(x) + x*(3.5355339059327379e-001 - x*(4.9500897298752622e-003
                       - x*(1.4838577128872821e-004 - x*4.4256301190009895e-006)));
  else
    return sqrt(std::pow(0.75*SQRTPI*x,double(4.0/3.0)) - PI*PI/6.0);
}


/*-----------------------------------------------------------------------
 *   GAMMA calculates f1/2(eta)/exp(eta) according to the approximate
 *   formula in casey's book,dummy arguement x=f1/2(eta).
 */
/* (2026-12-02) Two defects removed: the overflow guard compared x (n/Nc) with MaximumExponent = 76
 * instead of the exponent temx, so gamma fell from 3e-8 to 1e-30 at n/Nc = 76 (a 52 kT step with zero
 * derivative: Fermi=true equilibrium stalls); and Casey's two branches differ by 1.5 % at x = 10 (a C0
 * jump).  The exponent is now guarded (temx > 600) and the branches are blended with a C1 smoothstep
 * over 8 <= x <= 12, where both are accurate to about 1 %. */
inline double gamma_f_low(double x)
{
  const double a=3.53553e-1,b=4.95009e-3,c=1.48386e-4,d=4.42563e-6;
  return 1.0/exp(x*(a+x*(-b+x*(c-x*d))));
}
inline double gamma_f_high(double x)
{
  const double pi1=1.772453851e0,pi2=9.869604401e0;
  double temx=sqrt(std::pow(7.5e-1*pi1*x,double(4.e0/3.e0))-pi2/6.e0);
  if(temx > 600.0) return VerySmallNumericValue;
  return x/exp(temx);
}
inline  double gamma_f(double x)
{
  if(x<=0.0) return 1.0;
  if(x<=8.0) return gamma_f_low(x);
  if(x>=12.0) return gamma_f_high(x);
  double t=(x-8.0)/4.0, s=t*t*(3.0-2.0*t);
  return (1.0-s)*gamma_f_low(x)+s*gamma_f_high(x);
}

inline AutoDScalar gamma_f_low(const AutoDScalar &x)
{
  const double a=3.53553e-1,b=4.95009e-3,c=1.48386e-4,d=4.42563e-6;
  return 1.0/exp(x*(a+x*(-b+x*(c-x*d))));
}
inline AutoDScalar gamma_f_high(const AutoDScalar &x)
{
  const double pi1=1.772453851e0,pi2=9.869604401e0;
  AutoDScalar temx=sqrt(adtl::pow(7.5e-1*pi1*x,double(4.e0/3.e0))-pi2/6.e0);
  if(temx > 600.0) return VerySmallNumericValue;
  return x/exp(temx);
}
inline  AutoDScalar gamma_f(const AutoDScalar &x)
{
  if(x<=0.0) return 1.0;
  if(x<=8.0) return gamma_f_low(x);
  if(x>=12.0) return gamma_f_high(x);
  AutoDScalar t=(x-8.0)/4.0, s=t*t*(3.0-2.0*t);
  return (1.0-s)*gamma_f_low(x)+s*gamma_f_high(x);
}


/*-----------------------------------------------------------------------
 * airy.c CCMATH mathematics library source code.
 *
 * Copyright (C) 2000 Daniel A. Atkinson All rights reserved.
 * This code may be redistributed under the terms of the GNU library
 * public license (LGPL). ( See the lgpl.license file for details.)
 */
inline double airy(double x, int df)
{
  double f,y,a,b,s;
  int p;
  double u=.258819403792807,v=.355028053887817;
  if(x<=1.7 && x>= -6.9){
    y=x*x*x/9.;
    if(df){
      b= -(a=2./3.);
      v*=x*x/2.;
      u= -u;
    }
    else{
      a= -(b=1./3.);
      u*= -x;
    }
    for(p=1,f=u+v;;++p){
      v*=y/(p*(a+=1.));
      u*=y/(p*(b+=1.));
      f+=(s=u+v);
      if(fabs(s)<1.e-14) break;
    }
  }
  else{
    s=1./sqrt(v=3.14159265358979);
    y=fabs(x);
    if(df) s*=pow(y,.25);
    else s/=pow(y,.25);
    y*=2.*sqrt(y)/3.;
    if(x>0.){
      a=12./pow(y,.333);
      p=a*a;
      if(df) a= -7./36.;
      else a=5./36.;
      b=2.*(p+y);
      f=1.;
      u=x=0.;
      s*=exp(-y)/2.;
      for(; p>0 ;--p,b-=2.){
        y=(b*f-(p+1)*x)/(p-1+a/p);
        x=f;
        u+=(f=y);
      }
      if(df) f*= -s/u;
      else f*=s/u;
    }
    else{
      x=y-v/4.;
      y*=2.;
      b=.5;
      f=s;
      v=0.;
      if(df) a=2./3.;
      else a=1./3.;
      for(p=1; (u=fabs(s))>1.e-14 ;++p,b+=1.){
        s*=(a+b)*(a-b)/(p*y);
        if(fabs(s)>=u) break;
        if(!(p&1)){
          s= -s;
          f+=s;
        }
        else v+=s;
      }
      if(df) f=f*sin(x)+v*cos(x);
      else f=f*cos(x)-v*sin(x);
    }
  }
  return f;
}

#endif

