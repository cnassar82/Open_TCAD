/*************************************************************************
 *									 *
 *     Copyright c 1984 The board of trustees of the Leland Stanford 	 *
 *                      Junior University. All rights reserved.		 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of Stanford University. *
 *									 *
 *     Copyright c 1991 The board of regents of the University of 	 *
 *                      Florida.  All rights reserved.			 *
 *     This subroutine may not be used outside of the SUPREM4 computer	 *
 *     program without the prior written consent of the University of 	 *
 *     Florida.								 *
 *									 *
 *									 *
 *************************************************************************/
/*   imp_vert.c                Version 5.1     */
/*   Last Modification : 7/3/91 12:08:45 */

#include <stdio.h>
#include <math.h>
#include "global.h"
#include "constant.h"
#include "implant.h"

/************************************************************************
 *									*
 *	imp_vert() - This function returns a value between 0 and 1 	*
 *  corresponding to the value of the distribution function at the 	*
 *  given depth.							*
 *									*
 *  Original:	MEL	1/87						*
 *									*
 ************************************************************************/
double imp_vert(depth, dat)
double	depth ;
struct imp_info	*dat;
{
    double val = 0.0;   /* imp_model neither PEARS nor GAUSS: no profile (it was left unset) */

    if ( imp_model == PEARS ) {
	if ( depth < dat->maxz ) {
	    val = prson(depth - dat->vert[PRS_RP], dat);
	}
	else 
	    val = 0.0;
    }
    else if ( imp_model == GAUSS ) {
	if ( depth < dat->maxz ) {
	    val = (depth - dat->vert[GUS_RP]) / dat->vert[GUS_SIG];
	    val = exp( - val * val * 0.5 );
	}
	else val = 0.0;
    }
    return( val );
}
