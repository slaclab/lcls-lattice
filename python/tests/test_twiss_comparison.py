#!/bin/env python3

import re
import pytest
from subprocess import run, Popen, PIPE, STDOUT
import os, platform
from pytao import Tao
from pathlib import Path

my_env = os.environ.copy()
LCLS_LATTICE=my_env['LCLS_LATTICE']

supported = False
if (platform.system() == 'Linux'):
  supported = True

MODELS = [
'sc_bsyd',
'sc_sxr',
'sc_hxr',
'cu_sxr',
'cu_hxr',
'cu_spec',
'sc_dasel',
'sc_diag0',
'sc_diag02',
'sc_diagis',
'sc_hxr2',
'sc_sxr2',
'sc_bsyd2',
'sc_dasel2',
]

TOLS = {}             #beta_x, beta_y, end_s, e_tot, eta_x
TOLS['sc_bsyd']    =  (1e-5,   1e-5,   1e-9,   1e-9,   1e-3)
TOLS['sc_sxr']     =  (5e-5,   5e-5,   1e-9,   1e-9,   1e-3)
TOLS['sc_hxr']     =  (1e-5,   5e-5,   1e-9,   1e-9,   1e-3)
TOLS['sc_dasel']   =  (1e-5,   5e-5,   1e-9,   1e-9,   1e-3)
TOLS['sc_diag0']   =  (1e-5,   5e-5,   1e-9,   1e-9,   1e-3)
TOLS['sc_diag02']  =  (1e-5,   5e-5,   1e-9,   1e-9,   1e-3)
TOLS['sc_diagis']  =  (1e-5,   5e-5,   1e-9,   1e-9,   1e-3)
TOLS['cu_sxr']     =  (2e-2,   2e-2,   1e-9,   1e-9,   1e-3)
TOLS['cu_hxr']     =  (2e-2,   2e-2,   1e-9,   1e-9,   1e-3)
TOLS['cu_spec']    =  (2e-2,   2e-2,   1e-9,   1e-9,   1e-3)
TOLS['sc_hxr2']    =  (1e-5,   5e-5,   1e-9,   1e-9,   1e-3)
TOLS['sc_sxr2']    =  (1e-5,   5e-5,   1e-9,   1e-9,   1e-3)
TOLS['sc_bsyd2']   =  (1e-5,   5e-5,   1e-9,   1e-9,   1e-3)
TOLS['sc_dasel2']  =  (1e-5,   5e-5,   1e-9,   1e-9,   1e-3)

@pytest.fixture(scope='module',autouse=True)
def exec_mad8s():
  if not supported:
    pytest.skip('unsupported platform')
  for model in MODELS:
    mad8s_commands = open(LCLS_LATTICE+'/mad/'+model.upper()+'_CI_Testing.mad8')
    result = run([LCLS_LATTICE+'/mad8s'],cwd=LCLS_LATTICE+'/mad', stdin=mad8s_commands, capture_output=True, text=True)
    mad8s_commands.close()
    if "Unable to open DICT stream" in result.stdout:
      pytest.fail(f"dict file missing from mad directory for {model}:\n{result.stdout}")

    # Check for "Error" in test.echo file
    test_echo_path = LCLS_LATTICE + '/mad/test.echo'
    with open(test_echo_path, 'r') as echo_file:
        echo_content = echo_file.read()
        if "*** Error ***" in echo_content:
            pytest.fail(f"Error detected in test.echo for model {model}:\n{echo_content}")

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

#def get_active_fixer(tao):
#  names = tao.lat_list("fixer::*", "ele.name") 
#  print(names)
#  active = []
#  for ele in [tao.ele(name) for name in names]:
#    if ele.head.is_on:
#      print(ele.head.s_start)
#      return ele.name
#  return "beginning"

def get_used_line(tao):
  out = tao.cmd(f"show universe")
  text = "\n".join(out)
  m = re.search(r'Used line\(s\) in lat file:\s*"([^"]*)"', text)
  return m.group(1) if m else None

def get_treaty_point_s(tao):
  line = get_used_line(tao)
  if line.lower() in ['cu_sxr','cu_hxr','cu_spec']:
    treaty = 'WS02'
  elif line.lower() in ['sc_bsyd','sc_hxr','sc_sxr','sc_dasel','sc_diag0']:
    treaty = 'BEAM0'
  elif line.lower() in ['sc_diag02','sc_hxr2','sc_sxr2','sc_bsyd2','sc_dasel2','sc_diagis']:
    treaty = 'BEAM0LEI'
  else:
    print(f'line {line} not found in test_twiss_comparison.py')
  return 0 #tao.ele(treaty).head.s_start

def get_end_params_pytao(lattice_file):
  tao = Tao(lattice_file=lattice_file,noplot=True)
  s_treaty = get_treaty_point_s(tao)
  end_params = tao.ele_twiss("end",verbose=False)
  end_params['s'] = tao.lat_list("end","ele.s",verbose=False) - s_treaty
  end_params['e_tot'] = tao.lat_list("end","ele.e_tot",verbose=False)
  #make Twiss artifacts to assist with debugging
  s = tao.lat_list("*", "ele.s") - s_treaty
  bx = tao.lat_list("*", "ele.a.beta")
  by = tao.lat_list("*", "ele.b.beta")
  ex = tao.lat_list("*", "ele.a.eta")
  etot = tao.lat_list("*", "ele.e_tot")
  names = tao.lat_list("*", "ele.name")
  eta_nonloc_x = get_global_eta(tao)
  end_params['eta_nonloc_x'] = eta_nonloc_x[-1]
  artifact_file_name = Path(lattice_file).stem+'.twiss' 
  with open(artifact_file_name,'w') as f:
    for s_,bx_,by_,ex_,etot_,eta_nonloc_x_,name in zip(s,bx,by,ex,etot,eta_nonloc_x,names):
      f.write('{}   {}   {}   {}   {}   {}   {}\n'.format(s_,bx_,by_,ex_,etot_,eta_nonloc_x_,name))
  return end_params

def parse_file(file_name):
  data_lines = []
  with open(file_name,'r') as f:
    for line in f:
      if line.lstrip()[0] not in comments:
        data_lines.append(line.split())
  return data_lines

comments = ['!','*','@','$','#']

@pytest.mark.parametrize("model", MODELS)
def test_mad8s_ran(model):
  assert os.path.exists(LCLS_LATTICE+'/mad/'+model.upper()+'_GUN_CI.twiss')

@pytest.mark.parametrize("model", MODELS)
def test_bmad_mad8s_agreement(model,cl=False):
  # test 1
  # Compare beta_x and beta_y as the end of both the mad and bmad (cathode to dump) lines
  eps = TOLS[model]

  mad8_data = parse_file(LCLS_LATTICE+'/mad/'+model.upper()+'_GUN_CI.twiss')
  pytao_result = get_end_params_pytao(LCLS_LATTICE+'/bmad/models/'+model+'/'+model+'.lat.bmad')
    
  pytao_beta_x = pytao_result['beta_a']
  mad8_beta_x = float(mad8_data[-1][2])
  pytao_beta_y = pytao_result['beta_b']
  mad8_beta_y = float(mad8_data[-1][5])
  pytao_end_s = pytao_result['s'][0]
  mad8_end_s = float(mad8_data[-1][1])
  pytao_etot = pytao_result['e_tot'][0]
  mad8_etot = float(mad8_data[-1][26]) * 1e9
  pytao_eta_x = pytao_result['eta_nonloc_x']
  mad8_eta_x = float(mad8_data[-1][12])
  print(f'{pytao_eta_x=}   {mad8_eta_x}') #FOO

  floor = 1e-6
  test_beta_x = abs(pytao_beta_x-mad8_beta_x) / max( (abs(pytao_beta_x)+abs(mad8_beta_x))/2,floor)
  test_beta_y = abs(pytao_beta_y-mad8_beta_y) / max( (abs(pytao_beta_y)+abs(mad8_beta_y))/2,floor)
  test_s = abs(pytao_end_s-mad8_end_s)        / max( (abs(pytao_end_s)+abs(mad8_end_s))/2,floor)
  test_etot = abs(pytao_etot-mad8_etot)       / max( (abs(pytao_etot)+abs(mad8_etot))/2,floor)
  test_eta_x = abs(pytao_eta_x-mad8_eta_x)    / max( (abs(pytao_eta_x)+abs(mad8_eta_x))/2,floor)

  if cl:
    print(f'{test_beta_x < eps[0]:<3}  {"beta_x":10}  {test_beta_x} < {eps[0]}')
    print(f'{test_beta_y < eps[1]:<3}  {"beta_y":10}  {test_beta_y} < {eps[1]}')
    print(f'{test_s < eps[2]:<3}  {"s":10}  {test_s} < {eps[2]}')
    print(f'{test_etot < eps[3]:<3}  {"e_tot":10}  {test_etot} < {eps[3]}')
    #print(f'{test_eta_x < eps[4]:<3}  {"eta_x":10}  {test_eta_x} < {eps[4]}')
  else:
    assert test_beta_x < eps[0], f'beta_x fail {test_beta_x} < {eps[0]}'
    assert test_beta_y < eps[1], f'beta_y fail {test_beta_y} < {eps[1]}'
    assert test_s < eps[2], f's fail {test_s} < {eps[2]}'
    assert test_etot < eps[3], f'e_tot fail {test_etot} < {eps[3]}'
    #assert test_eta_x < eps[4], f'eta_x fail {test_eta_x} < {eps[4]}'

if __name__ == "__main__":
  for model in MODELS:
    print(model)
    test_bmad_mad8s_agreement(model,True)
