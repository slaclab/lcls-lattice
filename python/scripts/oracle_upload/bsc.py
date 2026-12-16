#!/bin/env python3

import os
import numpy as np
from dataclasses import dataclass, field
from collections import defaultdict
from pathlib import Path
import sys

def strmatch(n_str,N_lst,exact=False):
  """
  n_str is a string.
  N_lst is list of strings.

  This function returns the indexes of N_lst which contain n_str.

  If exact it true, then only exact matches there n_str == N_lst[ix] are returned.
  If exact is false, then n_str is treated as a prefix.  e.g. n_str='QA' would match 'QA01', 'QAdump', etc.
  """
  if not isinstance(N_lst,list):
    print('strmatch passed non-list. Stopping')
    stop
  if exact:
    return [ix for ix,n_ in enumerate(N_lst) if n_ == n_str]
  else:
    mylen = len(n_str)
    return [ix for ix,n_ in enumerate(N_lst) if n_[:mylen] == n_str]

@dataclass
class Element:
  name: str
  key: str
  s: float
  beta_a: float
  beta_b: float
  phi_a: float
  phi_b: float
  eta_x: float
  eta_y: float
  e_tot: float
  glo_eta_x: float

  def __post_init__(self):
    self.s = float(self.s)
    self.beta_a = float(self.beta_a)
    self.beta_b = float(self.beta_b)
    self.phi_a = float(self.phi_a)
    self.phi_b = float(self.phi_b)
    self.eta_x = float(self.eta_x)
    self.eta_y = float(self.eta_y)
    self.e_tot = float(self.e_tot)*1e-9  # [GeV]
    self.glo_eta_x = float(self.glo_eta_x)

@dataclass
class Lattice:
  elements: list[Element] = field(default_factory=list)
  names: list[str] = field(default_factory=list)

m_electron =  511e-6

# Specifications
# BSC Parameters (starting from J. Welch, LCLSII-TN-14-15, 2014)
min_XID0 = 8e-3    # set minimum X-BSC diameter (m) (except undulator is 0.005 m)
min_YID0 = 8e-3    # set minimum Y-BSC diameter (m) (except undulator is 0.005 m)
diag0_aperture = 20.0e-3
undulator_aperture = 5.0e-3
emit_worst = 1e-6    # worst case emittance (~2-times nominal)
nsig = 16    # max. num. sigma (betatron size)
dE1 = 0.120    # full core energy width in BC1 ( )
dE2 = 0.036    # full core energy width in BC2 ( )
dE4 = 0.010    # full core energy width after undulator or BSY dump ( )
steer1 = 1e-3    # max. steering range in und. (+- this value)
steer2 = 2e-3    # max. steering range everywere else (+- this value)
dx0 = 5e-3    # hor. addition to FW stay-clear if we are in an R56-compensating-chicane (any of the 4 bends) (m)
beta_margin = 2.0    # worst case beta scalar
eta_margin = 1.25    # worst case dispersion scalar (was 1.3 on 20MAR15)
vern = 0.01    # energy vernier after linac
EFEL = 0.02    # FEL energy loss after und. (was 2% on 20MAR15)
xf = 18e-3    # x-offset of beam at OTRDMP with X-band TCAV on (m) - was 15 mm on 07JUL17
xw = 12e-3    # x-full width of streaked beam at OTRDMP with X-band TCAV on (m) - was 18 mm on 07JUL17
chirp = 0.01    # FWHM energy spread due to optional linear chirp after linac (was 1% on 20MAR15)

#For DASEL
A =65e-9  #  m (effective beam admittance)
dp =0.02  #  1 (beam maximum relative energy error in the S30XL)
D =0.002  #  m (maximum residual beam orbit in S30XL)


if len(sys.argv) > 1:
  optics = sys.argv[1]
else:
  optics = 'TEST'

ips_raw = []
with open('ips.dump','r') as f:
  for line in f:
    if not line.startswith("#"):
      parts = line.split()
      ips_raw.append([parts[0], int(parts[1]), parts[2]])

#Filter ips data for only those in MODELS.
#The implicit sorting of ips by MODELS is importantant.
MODELS = ['cu_hxr', 'sc_sxr', 'sc_hxr', 'sc_bsyd', 'sc_diag0', 'cu_sxr', 'sc_dasel', 'sc_diag02', 'sc_diagis']
MODEL0 = {}
MODEL0['cu_hxr'] = 'LOADLOCK'
MODEL0['sc_sxr'] = 'BEGGUNB'
MODEL0['sc_hxr'] = 'BEAM0'
MODEL0['cu_sxr'] = 'LOADLOCK'
MODEL0['sc_bsyd'] = 'BEAM0'
MODEL0['sc_diag0'] = 'BEAM0'
MODEL0['sc_dasel'] = 'BEGSPA'
MODEL0['sc_diag02'] = 'BEAM0LEI'
MODEL0['sc_diagis'] = 'BEAM0LEI'
#MODELS = ['sc_sxr','sc_hxr','cu_hxr']
ips = []
for entry in ips_raw:
  for model_name in MODELS:
    if entry[0] == model_name:
      ips.append(entry)

#n_eles = {}

# The following cavities need to have A/B stripped from the end of their names.
cavs_to_fix_name = [f'CAVL{n:02d}5' for n in range(0,60)]
cavs_to_fix_name.append('CAVC012')
cavs_to_fix_name.append('CAVC022')
cavs_to_fix_name = tuple(cavs_to_fix_name)

def read_twiss_data(model):
  print(f'model: {model}')
  lat = Lattice()
  with open(model+'_twiss.dat','r') as f:
    for line in f:
      if line.strip() and not line.startswith('#'):
        lat.elements.append(Element(*line.split()))
        #Some cavities need the postfix A/B stripped
        if lat.elements[-1].name.startswith(cavs_to_fix_name):
          lat.elements[-1].name = lat.elements[-1].name[:-1]
  lat.names = [x.name for x in lat.elements]
  return lat

cu_hxr_marker = read_twiss_data('cu_hxr').names.index('BEGBSYH')
sc_hxr_marker = read_twiss_data('sc_hxr').names.index('BEGBSYH')
id_dasel_mark = strmatch('BLRDAS',read_twiss_data('sc_dasel').names)[-1] # downstream of BLRDAS
id_dasel_end = strmatch('ENDBSYA',read_twiss_data('sc_dasel').names)[-1] 

bsc_data={}
ordinal_offset = {}
for model in MODELS:
  lat = read_twiss_data(model)

  if model in ['sc_sxr','sc_hxr','sc_bsyd','sc_diag0','sc_dasel']:
    ordinal_offset[model] = lat.names.index('BEAM0') - 1
  else:
    ordinal_offset[model] = 0

  if model == 'sc_diag02':
    Ejit = 0.005    # estimated FW rel. energy jitter
  elif model == 'sc_diagis':
    Ejit = 0.01
  else: 
    Ejit = 0.001

  if model.startswith('cu_'): # BSC parameters for Cu linac beam
    dE3 = 0.1e-2    # full core energy width in post-linac
    Etrip = 0.235/2    # largest value @ 2.5 GeV (GeV)
  elif model.startswith('sc_'):
    dE3 = 0.016    # full core energy width in post-linac ( )
    Etrip = 0.016    # one SSA trip (GeV)

  if model == 'sc_diag0':
    dE0 = 0.04    # full core energy width in DIAG0 - before adding jitter, chirp ( )
  elif model == 'sc_diag02':
    chirp = 0
    dE0 = 0.01    # full core energy width in DIAG0 - before adding jitter, chirp ( )
  elif model == 'sc_diagis':
    chirp = 0
    dE0 = 0.038 # full core energy width in heater area - before adding jitter, chirp ( )
  else:
    dE0 = 0.058    # full core energy width in heater area - before adding jitter, chirp ( )

  if model == 'sc_diag0':
    idy = strmatch('TCYDG0',lat.names)[-1]
    idx = strmatch('TCXDG0',lat.names)[-1]
    S_TCYDG0 = lat.elements[idy].s    # S at exit Y-TCAV in DIAG0
    S_TCXDG0 = lat.elements[idx].s    # S at exit X-TCAV in DIAG0
  elif model == 'sc_diagis':
    id_tcx = strmatch('TCXDGI',lat.names)[-1]
    S_TCXDGI = lat.elements[id_tcx].s  # S at exit X-TCAV in DIAGI ... 10 mm minimum BSC d/s
  else:
    S_TCXDG0 = 1e10    # defualt to TcavX not in this beamline
    S_TCYDG0 = 1e10    # default to TcavY not in this beamline

  # Locate certain regions
  if model.startswith('cu_'):
    i_BSY = strmatch('BEGCLTH_0',lat.names)[0]    # entrance to BSY (Cu linac)

  S_XRstart=0   
  S_XRterm=0   
  S_TCX01=1e10   
  S_OTRDMP=0   
  for ix,ele in enumerate(lat.elements):
    if ele.name[1:8] == 'XRSTART':
      S_XRstart=ele.s    # S at undulator start
    elif ele.name[1:7] == 'XRTERM':
      S_XRterm=ele.s     # S at undulator exit (dumpline start)
    elif ele.name[0:5] == 'TCX01':
      S_TCX01=ele.s      # S at X-band TCAV exit (just after und's)
      i_TCX01=ix
    elif ele.name == 'MTCX' or ele.name[0:5] == 'MTCXB':
      mx0=ele.phi_a      # phase advance at center of X-band TCAV's
    elif ele.name[0:6] == 'OTRDMP':
      S_OTRDMP=ele.s   # S at dump (TCAV) screen
      bxf=ele.beta_a   # betaX at dump (TCAV) screen
      mxf=ele.phi_a    # phase advance to dump (TCAV) screen

  # R56 compensating chicanes (must add dx0 to horizontal stay-clear for each)
  R56names=['CCDLU','CCDLD','CC31B','CC32B','CC31','CC32','CC35','CC36']
  R56ids=[]
  for R56name in R56names:
    id1=strmatch(f'{R56name}BEG',lat.names) # chicane start
    id2=strmatch(f'{R56name}END',lat.names) # chicane end
    if id1 and id2:
      R56ids.extend(list(range(id1[0],id2[0]+1)))

  # BSC computation
  energy_spread=[0 for x in lat.elements]
  xt=[0 for x in lat.elements]     # make array, intitiaized to zeros and same size as S (for XTCAV kick)
  XID=[0 for x in lat.elements]    # horizontal stay-clear full height (empty array initially)
  YID=[0 for x in lat.elements]    # vertical stay-clear full height (empty array initially)
  Dia=[0 for x in lat.elements]    # Stay-clear full diameter, if cylindrical chamber (empty array initially)
  Emax = 4.0
  fname = f'BSC_{model}.txt'
  fout = open(fname,'w')
  print(f'Writing {fname}')
  fout.write('#ELEMENT              S (m)        BSCd (mm)    +BSCx (mm)     -BSCx (mm)    +BSCy (mm)     -BSCy (mm)\n')
  bsc_data[model] = [['','',0,0,0] for _ in lat.elements]
  start = False
  for ix,ele in enumerate(lat.elements):
    if not start:
      if ele.name == MODEL0[model]:
        start = True
    if not start:
      continue
    if model.startswith('cu_') and ix < i_BSY:
      continue
    if ele.name.endswith('?'):
      continue

    if model == 'sc_dasel':
      if ix > id_dasel_end:
        break
      if ix<=id_dasel_mark:
        f=0.5
      else:
        f=1
      XID[ix] = 1e3*float((np.sqrt(A*ele.beta_a) + np.abs(ele.eta_x*dp) + f*D))
      YID[ix] = 1e3*float((np.sqrt(A*ele.beta_b) + np.abs(ele.eta_y*dp) + f*D))
    else:
      if ix in R56ids:
        dx=dx0  # horizontal stay-clear addition for R56-compensating chicanes
      else:
        dx=0   # no additional horizontal stay-clear

      # min_XID and min_YID
      min_XID=min_XID0;  # default minimum XID
      min_YID=min_YID0;  # default minimum YID
      if model == 'sc_diagis':
        if ele.s > S_TCXDGI:
            min_XID = diag0_aperture
      else:
        if 0.07 < ele.e_tot < 0.12:  # ~heater or DIAG0
            # set minimum XID/YID (20 mm diam. after RF deflector in DIAG0)
            if ele.s > S_TCXDG0:
                min_XID = diag0_aperture

            if ele.s > S_TCYDG0:
                min_YID = diag0_aperture

        elif 3.7 < ele.e_tot < 8.2:  # post-linac
            if S_XRstart <= ele.s <= S_XRterm:  # in undulator
                min_XID = undulator_aperture  # minimum XID for undulator (m)
                min_YID = undulator_aperture  # minimum YID for undulator (m)

      # energy spread
      E = min(ele.e_tot,Emax)
      if 0.07 < ele.e_tot < 0.12:  # heater or DIAG0
          energy_spread[ix] = dE0 + 2*chirp + 2*Ejit
      elif 0.22 < ele.e_tot < 0.28:  # BC1
          energy_spread[ix] = dE1 + 2*chirp + 2*Ejit
      elif 1.3 < ele.e_tot < 1.9:  # BC2
          energy_spread[ix] = dE2 + chirp + 2*Ejit + Etrip/E
      elif 3.7 < ele.e_tot < 8.2:
          # post-linac (includes LCLS2cuS)
          # 3.8->3.7 & 4.2->8.2 for LCLSII-HE (July 17, 2017)
          if ele.s < S_XRstart:  # before undulator
              energy_spread[ix] = dE3 + chirp + vern + Ejit + Etrip/E  # includes LCLS2cuS
          elif ele.s > S_XRterm:  # after undulator
              if S_XRterm > 0:
                  energy_spread[ix] = dE4 + chirp + vern + EFEL + Ejit + Etrip/E  # HXR or SXR
              else:
                  energy_spread[ix] = dE4 + chirp + vern + Ejit + Etrip/E  # in BSY dumpline

      # steer
      if S_XRstart <= ele.s <= S_XRterm:
          steer = steer1 # in undulator
      else:
          steer = steer2  # default steering range

      # xt
      if ele.s > S_TCX01:
        xt[ix] = (xf + xw/2) * np.sqrt(ele.beta_a/bxf) * np.sin(ele.phi_a - mx0) / np.sin(mxf - mx0)

      # energy_spread_estimate = region_specific_base_dE + 2*optional_chirp + 2*jitter + dE_SSA_trip
      # xt = (offset_from_tcav + haf_width_from_tcav) * sqrt(beta/tcav_beta) * sin(phi-phi0)/sin(dump_phi-phi0)
      # XID[IX] = 0.5 * 2*nsig*sqrt(emit*beta*beta_scaler) + eta_scaler*|eta|*energy_spread_estimate + 2*steering_error * 2*xt + chicane_extra

      emit = emit_worst / (E/m_electron); # emitance along machine

      XID_ = 2*nsig*np.sqrt(emit*ele.beta_a*beta_margin) + eta_margin*np.abs(ele.eta_x)*energy_spread[ix] + 2*steer + 2*xt[ix] + dx
      YID_ = 2*nsig*np.sqrt(emit*ele.beta_b*beta_margin) + eta_margin*np.abs(ele.eta_y)*energy_spread[ix] + 2*steer

      XID[ix] = 1e3/2*float(max(XID_, min_XID))
      YID[ix] = 1e3/2*float(max(YID_, min_YID))

    Dia[ix] = 2*float(np.sqrt(XID[ix]**2 + YID[ix]**2))
    bsc_data[model][ix] = [ele.name, ele.key, Dia[ix], XID[ix], YID[ix]]

    fout.write('{:<16s}  {:>10.6e}  {:>10.6e}  {:>10.6e}  {:>10.6e}  {:>10.6e}  {:>10.6e}\n'.format(ele.name.rstrip('_'), ele.s, Dia[ix], XID[ix], -XID[ix], YID[ix], -YID[ix]))
  fout.close()


#--------------------------------------------------------------------------
# For elements with the same name, find the one with the largest Dia and
# apply its values to all elements with that name.
#--------------------------------------------------------------------------
for rows in bsc_data.values():
  first, last = {}, {}
  for ix, (name, key, *_) in enumerate(rows):
    if name == '' or key == 'Drift':
      continue
    first.setdefault(name, ix)
    last[name] = ix

  for name, start in first.items():
    end = last[name]
    if start == end:
      continue
    items = rows[max(start - 1, 0):end + 1]
    max_item = max(items, key=lambda x: x[2])
    for item in items:
      if item[0] == name:
        item[2:] = max_item[2:]  # rows are lists, so this modifies bsc_data in place

#---------------------------------------------------------
# Convert bsc_data to dict to avoid rube goldberg indexing 
#---------------------------------------------------------
bsc_data2 = {}
for model, rows in bsc_data.items():
  d = bsc_data2.setdefault(model, {})
  for ix, (name, key, dia, xid, yid) in enumerate(rows):
    if name:
      d[name] = val = [dia, xid, yid]

#-----------------------------------------------------
# write to AD_ACCEL collated output file
#-----------------------------------------------------
hxr_offset = sc_hxr_marker - cu_hxr_marker
outdir='oracle_upload'
fname=f'BSC-AD_ACCEL-{optics}.txt'
filepath = Path(outdir+'/'+fname)
filepath.parent.mkdir(parents=True, exist_ok=True)
with filepath.open('w') as f_all:
  print(f'Writing {fname}')
  f_all.write("#ELEMENT, Stayclear Dia (mm), +Horz (mm), -Horz (mm), +Vert (mm), -Vert (mm)\n")
  for model_name,ordinal,name in ips:
    if ordinal < 0:
      f_all.write(f'{name}, {0:>10.6e}, {0:>10.6e}, {0:>10.6e}, {0:>10.6e}, {0:>10.6e}\n')
      continue
    ordinal_offset_ = ordinal_offset[model_name]
    if model_name == 'cu_hxr':
      if ordinal < cu_hxr_marker:
        continue
      model_name = 'sc_hxr'
      ordinal = ordinal + hxr_offset

    if name.removesuffix('?') in bsc_data2[model_name]:
      x = bsc_data2[model_name][name.removesuffix('?')]
      f_all.write(f'{name}, {x[0]:>10.6e}, {x[1]:>10.6e},{-x[1]:>10.6e}, {x[2]:>10.6e},{-x[2]:>10.6e}\n')
    else:
      f_all.write(f'{name}, {0.0:>10.6e}, {0.0:>10.6e},{-0.0:>10.6e}, {0.0:>10.6e},{-0.0:>10.6e}\n')

#  #-----------------------------------------------------
#  # write to AD_ACCEL collated output file
#  #-----------------------------------------------------
#  hxr_offset = sc_hxr_marker - cu_hxr_marker
#  outdir='oracle_upload'
#  fname=f'BSC-AD_ACCEL-{optics}.txt'
#  filepath = Path(outdir+'/'+fname)
#  filepath.parent.mkdir(parents=True, exist_ok=True)
#  with filepath.open('w') as f_all:
#    print(f'Writing {fname}')
#    f_all.write("#ELEMENT, Stayclear Dia (mm), +Horz (mm), -Horz (mm), +Vert (mm), -Vert (mm)\n")
#    for model_name,ordinal,name in ips:
#      if ordinal < 0:
#        f_all.write(f'{name}, {0:>10.6e}, {0:>10.6e}, {0:>10.6e}, {0:>10.6e}, {0:>10.6e}\n')
#        continue
#      ordinal_offset_ = ordinal_offset[model_name]
#      if model_name == 'cu_hxr':
#        if ordinal < cu_hxr_marker:
#          continue
#        model_name = 'sc_hxr'
#        ordinal = ordinal + hxr_offset
#      if bsc_data[model_name][ordinal][0] != '':
#        x = bsc_data[model_name][ordinal + ordinal_offset_]
#        if x[0] != name.removesuffix('?'):
#          print(f'WARNING.  For {model_name}, ips.dump name >{name}< not match {model_name}_twiss.dat name >{x[0]}<')
#        f_all.write(f'{name}, {x[2]:>10.6e}, {x[3]:>10.6e},{-x[3]:>10.6e}, {x[4]:>10.6e},{-x[4]:>10.6e}\n')












