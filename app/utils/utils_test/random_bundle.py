# --- Needed For Testing
from numpy import linspace
from numpy.random import random as nprandom
from matplotlib.lines import Line2D
from random import choice, choices , randint
from string import ascii_letters
from typing import List
from app.models.plot import ModelLine, ModelLineStyle
from app.models.simulation import Parameter
from app.utils.utils_const import SimulationTag
from app.models.plot import ModelLineBundle



def make_random_name():
    return ''.join(choices(ascii_letters, k=5))

def make_random_number(n:int):
    ''' return random number between 10^n and 10^(n+1)-1'''
    return randint(10**n, 10**(n+1)-1)

def make_random_parameter(name , value):
    return Parameter( name = "P_NAME_" + name , label_text= "P_LABEL_"+ name , init_val= value )

def make_random_parameters_dict( parameters : List[Parameter]):
    return { par.label_text : float(par.init_val)  for par in parameters}

def make_random_color():
    return "#{:06x}".format(randint(0, 0xFFFFFF))

def make_random_tag():
    return choice(list(SimulationTag))

def make_random_model():
    return choice(["Mie", "Fresnel", "Rayleigh", "Huygens"])

def make_radom_model_line(color, parameters : List[Parameter]):
    x                  = linspace(0, 2, 80)
    y                  = nprandom(80)
    line               = Line2D(x,y, picker=True , pickradius=2)
    line.set_color(color)

    model_line         = ModelLine()
    model_line.id_line = "ID_L_" + str(make_random_number(5))
    model_line.line    = line
    model_line.linestyle = ModelLineStyle(color = color)
    line.set_gid(model_line.id_line)
    model_line.parameters = make_random_parameters_dict(parameters)

    return model_line

def make_radom_bundle_line():
    bundle              = ModelLineBundle()
    bundle.id_bundle    = make_random_name() 
    bundle.tag          = make_random_tag()
    bundle.model        = make_random_model()
    
    # --- Parameters 
    number_parameters = 3
    list_parameters   = []
    for _ in range(number_parameters):
        name    = make_random_name()
        value   = make_random_number(make_random_number(0))
        param   = make_random_parameter(name,value)
        list_parameters.append(param)

    # --- Lines 
    number_lines        = make_random_number(0)
    color               = make_random_color()
    
    list_model_lines    = []
    for _ in range(number_lines):
        model_line      = make_radom_model_line(color,list_parameters)
        list_model_lines.append(model_line) 

    # --- Add Lines and Parameters to Bundle
    bundle.parameters  = list_parameters 
    bundle.add_model_lines(list_model_lines)

    return bundle


"""
--------------------------       --------------------------
-------------------------- TESTS --------------------------
--------------------------       --------------------------
"""

''' python -m app.utils.utils_test.random_bundle '''

if __name__ == "__main__":


    import numpy as np
    import matplotlib.pyplot as plt


    bundle = make_radom_bundle_line()
    fig, ax = plt.subplots()

    for model_line in bundle.model_lines:
        ax.add_line(model_line.line)

    plt.show()




