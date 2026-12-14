#!/bin/env python3

from pytao import Tao
import os
import sys
import re
import numpy as np
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import json
from multiprocessing import Pool

special_names = {
'L0A':'L0A___',
'L0B':'L0B___',
'L1X':'L1X___',
}

params = ['s','beta_a','beta_b','phi_a','phi_b','eta_x','eta_y','e_tot']
skips = ['FIXER']

LCLS_LATTICE_ENV = os.getenv('LCLS_LATTICE')
if LCLS_LATTICE_ENV is None:
  print('Error:  LCLS_LATTICE is not set')
  sys.exit(1)

BDIR = f'{LCLS_LATTICE_ENV}/bmad/'
#MODELS=['sc_sxr','sc_hxr','sc_bsyd','sc_diag0','sc_dasel','cu_sxr','cu_hxr',
#        'sc_sxr2','sc_hxr2','sc_bsyd2','sc_dasel2','sc_diag02', 'sc_diagis',
#        'sc_sxr_beam0','sc_hxr_beam0','sc_bsyd_beam0','sc_dasel_beam0','sc_diag0_beam0']
MODELS=['sc_sxr','sc_hxr','sc_bsyd','sc_diag0','sc_dasel','sc_diag02', 'sc_diagis',
        'cu_sxr','cu_hxr','sc_hxr2','sc_sxr2','sc_dasel2','sc_bsyd2',
        'sc_sxr_beam0','sc_hxr_beam0','sc_bsyd_beam0','sc_dasel_beam0','sc_diag0_beam0']
#MODELS=['sc_sxr','sc_hxr','sc_bsyd','sc_diag0', 'cu_sxr', 'cu_hxr', 'sc_dasel', 'sc_diag02', 'sc_diagis']
#BEAM0_LATS=['sc_sxr','sc_hxr','sc_bsyd','sc_diag0','sc_dasel']

USE_FIXER = {}
USE_FIXER['sc_sxr'] = 'fixer_beam0'
LATFILE = {}
for model in MODELS:
  LATFILE[model] = f'{LCLS_LATTICE_ENV}/bmad/survey_models/{model}.lat.bmad'
  #LATFILE[model] = f'{LCLS_LATTICE_ENV}/bmad/models/{model}/{model}.lat.bmad'
  #if model in BEAM0_LATS:
  #  LATFILE[model] = f'{LCLS_LATTICE_ENV}/bmad/models/{model}/{model}.lat.bmad@{model}i'
  #else:
  #  LATFILE[model] = f'{LCLS_LATTICE_ENV}/bmad/models/{model}/{model}.lat.bmad'

def my_lat_list(ix, p):
  if p == 0:
    ret = 0
  else:
    ret = tao.lat_list(ix, f'ele.{p}')[0]
  return ret

key_dict = {}
with open(f'unified_keys.dat','r') as fkey:
  for line in fkey:
    if line.strip().startswith("#"):
      continue
    data = line.split()
    name, madk = data[0:2]
    dbkey = ''
    if len(data) > 2:
      dbkey = data[2]
    key_dict[name] = [madk,dbkey]

timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

def double_round_new(x, ndigits):
  # handle float noise in a consistent manner.
  # eg ensure numbers like 0.1000049999999 are rounded to 5 digits as 0.10001
  # also ensure numbers like 0.145608456 are rounded to 6 digits as 0.145608
  d = Decimal.from_float(x)                 # keep exact float value
  q = Decimal(1).scaleb(-ndigits)           # 10**(-ndigits)
  return float(d.quantize(q, rounding=ROUND_HALF_UP))

def get_active_fixer(tao):
  names = tao.lat_list("fixer::*", "ele.name") 
  active = []
  for ele in [tao.ele(name) for name in names]:
    if ele.head.is_on:
      return ele.name
  return "beginning"


header  = '#name           key         ' + ''.join([f'{p:>19s}' for p in params]) + f'{"global_eta_x":>19s}' + '\n'

def get_global_eta(tao):
  ix_eles = tao.lat_list('*', 'ele.ix_ele')
  n = len(ix_eles)
  tao.cmd(f"pipe data_d2_create 1@nl^^1^^x^^1^^{n}")
  tao.cmd("set global lattice_calc_on = F")
  for i, ix in enumerate(ix_eles, start=1):
    tao.cmd(f"set data -silent nl.x[{i}]|data_type = eta_nonloc.x")      # applies to the whole d1 array
    tao.cmd(f"set data nl.x[{i}]|ele_name = {ix}")
  tao.cmd("set global lattice_calc_on = T")
  eta_nonloc_x = [r["model_value"] for r in tao.data_d_array("nl", "x")]
  return eta_nonloc_x

def process_model(model):
  global tao  # one Tao per worker process; my_lat_list uses it
  header_counter = 50
  print(f'model {model}', flush=True)
  with open(model+'_twiss.dat','w') as f:
    f.write(f'# Linux    Bmad Twiss/{timestamp}\n')
    tao = Tao(lattice_file=LATFILE[model], noplot=True)
    #move start point to beginning for global dispersion calculation
    if model in USE_FIXER:
      print(f'using fixer for {model}')
      tao.cmd(f'fixer save {USE_FIXER[model]}')
      tao.cmd(f'fixer activate {USE_FIXER[model]}')
    active_fixer = get_active_fixer(tao)
    header2 = f'# active fixer is {active_fixer}\n'
    f.write(header2)
    eta_nonloc_x = get_global_eta(tao)
    ix_eles = tao.lat_list('*', 'ele.ix_ele')

    suml = 0
    for ix in ix_eles[:-1]:
      if header_counter >= 50:
        f.write(header)
        header_counter = 0
      header_counter += 1
      name = tao.lat_list(ix,'ele.name')[0]
      key = tao.lat_list(ix,'ele.key')[0]
      if key.upper() in skips:
        print(f'skipping {name}')
        continue
      inspect_name = name.split('#')
      split_bend = None
      if len(inspect_name) > 1:
        if inspect_name[0] in special_names:
          name = special_names[inspect_name[0]] + inspect_name[1]
        elif key == 'Lcavity' and not name.startswith(('TCAV','K','TCX','TCY')):
          if inspect_name[1] == '1':
            name = inspect_name[0] + "A"
          elif inspect_name[1] == '2':
            name = inspect_name[0] + "B"
        elif key == 'Lcavity' and name.startswith('K'):
            name = inspect_name[0] + inspect_name[1]
        elif key in ('Solenoid','Quadrupole','Sextupole','Lcavity'):
          name = inspect_name[0]
        elif key == 'SBend':
          if inspect_name[1] == '1':
            split_bend = 0
            name = inspect_name[0]
          elif inspect_name[1] == '2':
            split_bend = 1
            name = inspect_name[0]
        else:
            name = inspect_name[0]

      if split_bend is not None:
        match = [key for key in key_dict if key[:-1] == name]
        #For split bends, get name from key_dict
        #name = match[split_bend]
      else:
        match = [key for key in key_dict if key == name]

      if match:
        pass
      elif name == 'BEGINNING':
        name = 'INITIAL'
      else:
        #If element not in key dictionary, does not go into Oracle Upload
        print(f'{name} not in dictionary')
        continue

      vals = [my_lat_list(ix,p) for p in params]
      vals.append(eta_nonloc_x[ix])

      line = f'{name[:13]:<13s}   {key:<15s}' + '   '.join([f'{x:>16.9E}' for x in vals])
      line = line + '\n'

      f.write(line)

if __name__ == '__main__':
  # Default 'fork' start method on Linux: workers inherit the globals above.
  # Each worker creates its own Tao instance (Tao is not thread safe, so use processes).
  with Pool(processes=min(len(MODELS), os.cpu_count() or 1)) as pool:
    pool.map(process_model, MODELS, chunksize=1)
