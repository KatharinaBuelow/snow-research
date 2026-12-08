#!/usr/bin/env python3
import os
import glob
import pandas as pd
import os
import glob
import shutil

import xarray as xr
import numpy as np
#from pyhomogenize import open_xrdataset
import seaborn as sns
#
from cmcrameri import cm
import subprocess

class CdoWrapper:
    def __init__(self):
        self.forceOutput = True

    def ensmean(self, input_files=None, output=None, input=None):
        if input_files is None and input is not None:
            input_files = input
        if isinstance(input_files, str):
            input_files = [input_files]
        if not input_files:
            raise ValueError("No input files provided to cdo ensmean.")
        if output is None:
            raise ValueError("No output file provided to cdo ensmean.")
        cmd = ["cdo", "-O", "ensmean", *input_files, output]
        subprocess.run(cmd, check=True)
        return output
  
cdo = CdoWrapper()
forceCDO = True


def calculate_ensemble_robustness(
        da_diff,
        da_sig,
        ensemble_dim,
        compute=True,
):
    def _where(
            da,
            rel_op,
            rel_value=0,
            then_value=1,
            else_value=0,
    ):
        if rel_op == ">":
            return xr.where(da > rel_value, then_value, else_value)
        if rel_op == "<":
            return xr.where(da < rel_value, then_value, else_value)
        if rel_op == "==":
            return xr.where(da == rel_value, then_value, else_value)
        raise("relational operator {} not known.").format(rel_op)

    def _percentage(da, da_ref, dim):
        da_s = da.sum(dim=dim)
        da_c = da_ref.count(dim=dim)
        return xr.where(da_c > 0, da_s / da_c, np.nan)
    
    diff_p = _where(da_diff, ">")
    diff_n = _where(da_diff, "<")
    #diff_0 = _where(ds[diff], "==")
    diff_p_p = _percentage(diff_p, da_diff, ensemble_dim)
    diff_n_p = _percentage(diff_n, da_diff, ensemble_dim)
    #diff_0_p = _percentage(diff_0, ds[diff], ensemble_dim)

    sig_p = _where(diff_p, "==", rel_value=1, then_value=da_sig)
    sig_n = _where(diff_n, "==", rel_value=1, then_value=da_sig)
    #sig_0 = _where(diff_0, "==", rel_value=1, then_value=ds[sig])
    sig_p_p = _percentage(sig_p, da_diff, ensemble_dim)
    sig_n_p = _percentage(sig_n, da_diff, ensemble_dim)
    #sig_0_p = _percentage(sig_0, ds[diff], ensemble_dim)

    da = xr.where(((diff_p_p >= 2/3) & (sig_p_p >= 1/2)), 1, 0)
    da = xr.where(((diff_n_p >= 2/3) & (sig_n_p >= 1/2)), -1, da)
    if compute is True:
        da = da.compute()
    return da


def ensemblemean_exp(outdatadir, var):
    ''' calculate mean for each scenario'''
    for timeslice in ['1972_2001', '2022_2051', '2070_2099']:
        for exp in ['rcp26','rcp45','rcp85']:
            outputfile=os.path.join(outdatadir,'ENS_MEAN_PRO_'+timeslice+'_'+exp+'.nc')
            ensemble_mean_files = glob.glob(os.path.join(outdatadir, 'MEAN_'+timeslice+'*'+exp+'*.nc'))
            print('ensemble_mean_files =', ensemble_mean_files)
            cdo.ensmean(input=ensemble_mean_files, output=outputfile)
            print('Ensemble mean is calculated:', outputfile)
            if timeslice != "1972_2001":
                
                ensemble_sig_files = glob.glob(os.path.join(outdatadir, 'significance_pro_'+timeslice+'*'+exp+'*.nc'))
                                               
                datasets = []
                for ifile in ensemble_sig_files:
                    ds = xr.open_mfdataset(ifile, decode_times=False) 
                    print('ifile =', ifile)
                    #
                    filename=ifile.split('/')[7]
                    #significance_pro_2070_2099_NOAA-GFDL-GFDL-ESM2G_rcp26_r1i1p1_GERICS-REMO2015.nc
                    #significance_2022_2051_MPI-M-MPI-ESM-LR_rcp85_r3i1p1_CLMcom-ETH-COSMO-crCLIM-v1.1.nc'
                    tmp=filename.split('_')[7]
                    RCM=tmp.split('.')[0]
                    print(RCM)
                    if RCM == "CLMcom-ETH-COSMO-crCLIM-v1":
                        print(RCM)
                        ds.attrs["driving_model_id"] = "MPI-ESM-LR"
                        ds.attrs["model_id"] = "CLMcom-ETH-COSMO-crCLIM-v1.1"
                        
                    gcm = ds.attrs["driving_model_id"]
                    rcm = ds.attrs["model_id"]
                    gcmrcm = "{}-{}".format(gcm, rcm)
                    ds = ds.assign_coords({"GCM-RCM": gcmrcm})
                    ds = ds.drop_vars([var, "p_value", "time", "time_bnds"], errors="ignore")
                    ds["significance"] = ds["significance"].expand_dims("GCM-RCM")
                    ds[var+"_diff"] = ds[var+"_diff"].expand_dims("GCM-RCM")
                    datasets += [ds]
                ds_total = xr.concat(datasets, dim="GCM-RCM", data_vars=[var+"_diff_pro", "significance"], compat="override", coords="minimal")
                #
                print('start to calculate ensemlbe robustness')
                ds_total["robustness"] = calculate_ensemble_robustness(
                    da_diff=ds_total[var+"_diff_pro"],
                    da_sig=ds_total["significance"],
                    ensemble_dim="GCM-RCM",
                )
                ds_total[var+"_ensemble_diff_pro"] = ds_total[var+"_diff_pro"].mean(dim="GCM-RCM")
                outputfile=os.path.join(outdatadir,'ENS_ROBUSTNESS_PRO_'+timeslice+'_'+exp+'.nc')
                ds_total.to_netcdf(outputfile)
                print('Ensemble robustness is calculated:', outputfile)
            
    return


#outdatadir='/work/ch0636/g300047/SNOW-RESEARCH/HORIZONTAL-NA/SNOWDAY-timeslice'
outdatadir='/work/ch0636/g300047/SNOW-RESEARCH/HORIZONTAL-NA/SNW-timeslice-pro'
var='snw'
ensemblemean_exp(outdatadir,var=var)


