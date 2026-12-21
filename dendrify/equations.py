# Templates of frequently used models and mechanisms.
# In `library`, {0} is the compartment suffix and {1} the synapse tag;
# `library_point` holds the same models for point neurons (no suffix).

# Membrane models that can be passed as `model=` to Compartment/Soma and
# PointNeuronModel (a Dendrite accepts only 'passive').
MEMBRANE_MODELS = ('adex', 'adaptiveIF', 'cadex', 'cadIF', 'leakyIF', 'passive')

# Synaptic channels accepted by `synapse()`.
SYNAPTIC_CHANNELS = ('AMPA', 'NMDA', 'GABA', 'GABA_A', 'GABA_B')
# 'GABA' and 'GABA_A' are the same model; 'GABA_A' has its own variable names
# and reversal potential (E_GABA_A).

# Parameters that some library models need and that get a default value.
# 'gamma_A' is the steepness of the subthreshold adaptation of 'cadIF'.
def model_defaults(model: str, suffix: str) -> dict:
    """Default values of the extra parameters a library model needs."""
    from brian2.units import mV
    if model == 'cadIF':
        # steepness of the subthreshold adaptation (was hardcoded as 1/mV)
        return {f'gamma_A{suffix}': 1/mV}
    return {}

library = {
    # Conductance-based adaptive exponential integrate & fire (CAdEx;
    # Gorski, Depannemaecker & Destexhe 2021, doi:10.1162/neco_a_01342):
    'cadex': ('dV{0}/dt = (gL{0} * (EL{0}-V{0}) + gL{0}*DeltaT{0}*exp((V{0}-Vth{0})/DeltaT{0}) + I{0} + gA{0}*(EA{0} - V{0})) / C{0}  :volt\n'
             'dgA{0}/dt = (-gA{0} + gAmax{0}/(exp((-V{0} + VA{0})/DeltaA{0}) + 1))/tauA{0} : siemens\n'
             'I{0} = I_ext{0}  :amp\n'
             'I_ext{0}  :amp'),

    # Adaptive exponential integrate & fire:
    'adex': ('dV{0}/dt = (gL{0} * (EL{0}-V{0}) + gL{0}*DeltaT{0}*exp((V{0}-Vth{0})/DeltaT{0}) + I{0} - w{0}) / C{0}  :volt\n'
             'dw{0}/dt = (a{0} * (V{0}-EL{0}) -w{0}) / tauw{0}  :amp\n'
             'I{0} = I_ext{0}  :amp\n'
             'I_ext{0}  :amp'),

    # Leaky integrate and fire with adaptation:
    'adaptiveIF': ('dV{0}/dt = (gL{0} * (EL{0}-V{0}) + I{0} - w{0}) / C{0}  :volt\n'
                   'dw{0}/dt = (a{0} * (V{0}-EL{0}) - w{0}) / tauw{0}  :amp\n'
                   'I{0} = I_ext{0}  :amp\n'
                   'I_ext{0}  :amp'),

    # Conductance-based integrate and fire with adaptation:
    'cadIF': ('dV{0}/dt =  (gL{0}*(EL{0}-V{0}) + I{0} - w{0}) / C{0} :volt \n'
              'w{0} = gA{0} * (V{0}-EA{0}) :amp \n'
              'dgA{0}/dt = (gAmax{0} * abs(V{0}-EA{0}) * gamma_A{0} - gA{0}) / tauA{0} :siemens \n'
              'I{0} = I_ext{0}  :amp \n'
              'I_ext{0}  :amp'),

    # Leaky integrate and fire:
    'leakyIF': ('dV{0}/dt = (gL{0} * (EL{0}-V{0}) + I{0}) / C{0}  :volt\n'
                'I{0} = I_ext{0}  :amp\n'
                'I_ext{0}  :amp'),

    # Leaky membrane:
    'passive': ('dV{0}/dt = (gL{0} * (EL{0}-V{0}) + I{0}) / C{0}  :volt\n'
                'I{0} = I_ext{0}  :amp\n'
                'I_ext{0}  :amp'),

    # AMPA equations with instant rise (only decay kinetics):
    'AMPA': ('I_AMPA_{1}_{0} = g_AMPA_{1}_{0} * (E_AMPA-V_{0}) * s_AMPA_{1}_{0} * w_AMPA_{1}_{0}  :amp\n'
             'ds_AMPA_{1}_{0}/dt = -s_AMPA_{1}_{0} / t_AMPA_decay_{1}_{0}  :1'),

    # AMPA equations with rise and decay kinetics:
    'AMPA_rd': ('I_AMPA_{1}_{0} = g_AMPA_{1}_{0} * (E_AMPA-V_{0}) * x_AMPA_{1}_{0} * w_AMPA_{1}_{0}  :amp\n'
                'dx_AMPA_{1}_{0}/dt = (-x_AMPA_{1}_{0}/t_AMPA_decay_{1}_{0}) + s_AMPA_{1}_{0}/ms  :1\n'
                'ds_AMPA_{1}_{0}/dt = -s_AMPA_{1}_{0} / t_AMPA_rise_{1}_{0}  :1'),

    # GABA equations with instant rise (only decay kinetics):
    'GABA': ('I_GABA_{1}_{0} = g_GABA_{1}_{0} * (E_GABA-V_{0}) * s_GABA_{1}_{0} * w_GABA_{1}_{0}  :amp\n'
             'ds_GABA_{1}_{0}/dt = -s_GABA_{1}_{0} / t_GABA_decay_{1}_{0}  :1'),

    # GABA equations with rise and decay kinetics:
    'GABA_rd': ('I_GABA_{1}_{0} = g_GABA_{1}_{0} * (E_GABA-V_{0}) * x_GABA_{1}_{0} * w_GABA_{1}_{0}  :amp\n'
                'dx_GABA_{1}_{0}/dt = (-x_GABA_{1}_{0}/t_GABA_decay_{1}_{0}) + s_GABA_{1}_{0}/ms  :1\n'
                'ds_GABA_{1}_{0}/dt = -s_GABA_{1}_{0} / t_GABA_rise_{1}_{0}  :1'),

    # GABA_B (Gerstner et al. 2014, Neuronal Dynamics, Eq. 3.3). The
    # conductance kernel of one spike is
    #     K(t) = [1 - exp(-t/t_rise)] * [a*exp(-t/t_decay) + (1-a)*exp(-t/t_decay_slow)]
    # and kernels of successive spikes add up. The impulse variable s (the one
    # incremented on a presynaptic spike) drives linear filters whose sum
    # equals K(t) exactly:
    #     x = exp(-t/t_decay) - exp(-t/tf)               (1/tf = 1/t_rise + 1/t_decay)
    #     y = exp(-t/t_decay_slow) - exp(-t/tf)
    #     z = exp(-t/ts) - exp(-t/tf)                    (1/ts = 1/t_rise + 1/t_decay_slow)
    #     K = a*x + (1-a)*(y - z)
    # Single decay (a = 1):
    'GABA_B': ('I_GABA_B_{1}_{0} = g_GABA_B_{1}_{0} * (E_GABA_B-V_{0}) * x_GABA_B_{1}_{0} * w_GABA_B_{1}_{0}  :amp\n'
               'dx_GABA_B_{1}_{0}/dt = -x_GABA_B_{1}_{0}/t_GABA_B_decay_{1}_{0} + s_GABA_B_{1}_{0}/t_GABA_B_rise_{1}_{0}  :1\n'
               'ds_GABA_B_{1}_{0}/dt = -s_GABA_B_{1}_{0} * (1/t_GABA_B_rise_{1}_{0} + 1/t_GABA_B_decay_{1}_{0})  :1'),

    # Fast and slow decay:
    'GABA_B_slow': ('I_GABA_B_{1}_{0} = g_GABA_B_{1}_{0} * (E_GABA_B-V_{0}) * (frac_GABA_B_{1}_{0}*x_GABA_B_{1}_{0} + (1-frac_GABA_B_{1}_{0})*(y_GABA_B_{1}_{0} - z_GABA_B_{1}_{0})) * w_GABA_B_{1}_{0}  :amp\n'
                    'dx_GABA_B_{1}_{0}/dt = -x_GABA_B_{1}_{0}/t_GABA_B_decay_{1}_{0} + s_GABA_B_{1}_{0}/t_GABA_B_rise_{1}_{0}  :1\n'
                    'dy_GABA_B_{1}_{0}/dt = -y_GABA_B_{1}_{0}/t_GABA_B_decay_slow_{1}_{0} + s_GABA_B_{1}_{0} * (1/t_GABA_B_rise_{1}_{0} + 1/t_GABA_B_decay_{1}_{0} - 1/t_GABA_B_decay_slow_{1}_{0})  :1\n'
                    'dz_GABA_B_{1}_{0}/dt = -z_GABA_B_{1}_{0} * (1/t_GABA_B_rise_{1}_{0} + 1/t_GABA_B_decay_slow_{1}_{0}) + s_GABA_B_{1}_{0} * (1/t_GABA_B_decay_{1}_{0} - 1/t_GABA_B_decay_slow_{1}_{0})  :1\n'
                    'ds_GABA_B_{1}_{0}/dt = -s_GABA_B_{1}_{0} * (1/t_GABA_B_rise_{1}_{0} + 1/t_GABA_B_decay_{1}_{0})  :1'),

    # NMDA equations with instant rise (only decay kinetics):
    'NMDA': ('I_NMDA_{1}_{0} = g_NMDA_{1}_{0} * (E_NMDA-V_{0}) * s_NMDA_{1}_{0} / (1 + Mg_con * exp(-Alpha_NMDA*(V_{0}/mV+Gamma_NMDA)) / Beta_NMDA) * w_NMDA_{1}_{0}  :amp\n'
             'ds_NMDA_{1}_{0}/dt = -s_NMDA_{1}_{0}/t_NMDA_decay_{1}_{0}  :1'),

    # NMDA equations with rise and decay kinetics:
    'NMDA_rd': ('I_NMDA_{1}_{0} = g_NMDA_{1}_{0} * (E_NMDA-V_{0}) * x_NMDA_{1}_{0} / (1 + Mg_con * exp(-Alpha_NMDA*(V_{0}/mV+Gamma_NMDA)) / Beta_NMDA) * w_NMDA_{1}_{0}  :amp\n'
                'dx_NMDA_{1}_{0}/dt = (-x_NMDA_{1}_{0}/t_NMDA_decay_{1}_{0}) + s_NMDA_{1}_{0}/ms  :1\n'
                'ds_NMDA_{1}_{0}/dt = -s_NMDA_{1}_{0} / t_NMDA_rise_{1}_{0}  :1'),

    # Ornstein-Uhlenbeck noise current (randn-based, see Compartment.noise):
    'noise': 'dI_noise_{0}/dt = (mean_noise_{0}-I_noise_{0}) / tau_noise_{0} + sigma_noise_{0} * (sqrt(2/(tau_noise_{0}*dt)) * randn()) :amp'
}

library_point = {
    # Conductance-based adaptive exponential integrate & fire (CAdEx;
    # Gorski, Depannemaecker & Destexhe 2021, doi:10.1162/neco_a_01342):
    'cadex': ('dV/dt = (gL * (EL-V) + gL*DeltaT*exp((V-Vth)/DeltaT) + I + gA*(EA - V)) / C  :volt\n'
             'dgA/dt = (-gA + gAmax/(exp((-V + VA)/DeltaA) + 1))/tauA : siemens\n'
             'I = I_ext  :amp\n'
             'I_ext  :amp'),

    # Adaptive exponential integrate & fire:
    'adex': ('dV/dt = (gL * (EL-V) + gL*DeltaT*exp((V-Vth)/DeltaT) + I - w) / C  :volt\n'
             'dw/dt = (a * (V-EL) -w) / tauw  :amp\n'
             'I = I_ext  :amp\n'
             'I_ext  :amp'),

    # Leaky integrate and fire with adaptation:
    'adaptiveIF': ('dV/dt = (gL * (EL-V) + I - w) / C  :volt\n'
                   'dw/dt = (a * (V-EL) - w) / tauw  :amp\n'
                   'I = I_ext  :amp\n'
                   'I_ext  :amp'),

    # Conductance-based integrate and fire with adaptation:
    'cadIF': ('dV/dt =  (gL*(EL-V) + I - w) / C :volt \n'
              'w = gA * (V-EA) :amp \n'
              'dgA/dt = (gAmax * abs(V-EA) * gamma_A - gA) / tauA :siemens \n'
              'I = I_ext  :amp \n'
              'I_ext  :amp'),

    # Leaky integrate and fire:
    'leakyIF': ('dV/dt = (gL * (EL-V) + I) / C  :volt\n'
                'I = I_ext  :amp\n'
                'I_ext  :amp'),

    # Leaky membrane:
    'passive': ('dV/dt = (gL * (EL-V) + I) / C  :volt\n'
                'I = I_ext  :amp\n'
                'I_ext  :amp'),

    # AMPA equations with instant rise (only decay kinetics):
    'AMPA': ('I_AMPA_{0} = g_AMPA_{0} * (E_AMPA-V) * s_AMPA_{0} * w_AMPA_{0}  :amp\n'
             'ds_AMPA_{0}/dt = -s_AMPA_{0} / t_AMPA_decay_{0}  :1'),

    # AMPA equations with rise and decay kinetics:
    'AMPA_rd': ('I_AMPA_{0} = g_AMPA_{0} * (E_AMPA-V) * x_AMPA_{0} * w_AMPA_{0}  :amp\n'
                'dx_AMPA_{0}/dt = (-x_AMPA_{0}/t_AMPA_decay_{0}) + s_AMPA_{0}/ms  :1\n'
                'ds_AMPA_{0}/dt = -s_AMPA_{0} / t_AMPA_rise_{0}  :1'),

    # GABA equations with instant rise (only decay kinetics):
    'GABA': ('I_GABA_{0} = g_GABA_{0} * (E_GABA-V) * s_GABA_{0} * w_GABA_{0}  :amp\n'
             'ds_GABA_{0}/dt = -s_GABA_{0} / t_GABA_decay_{0}  :1'),

    # GABA equations with rise and decay kinetics:
    'GABA_rd': ('I_GABA_{0} = g_GABA_{0} * (E_GABA-V) * x_GABA_{0} * w_GABA_{0}  :amp\n'
                'dx_GABA_{0}/dt = (-x_GABA_{0}/t_GABA_decay_{0}) + s_GABA_{0}/ms  :1\n'
                'ds_GABA_{0}/dt = -s_GABA_{0} / t_GABA_rise_{0}  :1'),

    # GABA_B (see the explanation in `library`), single decay:
    'GABA_B': ('I_GABA_B_{0} = g_GABA_B_{0} * (E_GABA_B-V) * x_GABA_B_{0} * w_GABA_B_{0}  :amp\n'
               'dx_GABA_B_{0}/dt = -x_GABA_B_{0}/t_GABA_B_decay_{0} + s_GABA_B_{0}/t_GABA_B_rise_{0}  :1\n'
               'ds_GABA_B_{0}/dt = -s_GABA_B_{0} * (1/t_GABA_B_rise_{0} + 1/t_GABA_B_decay_{0})  :1'),

    # Fast and slow decay:
    'GABA_B_slow': ('I_GABA_B_{0} = g_GABA_B_{0} * (E_GABA_B-V) * (frac_GABA_B_{0}*x_GABA_B_{0} + (1-frac_GABA_B_{0})*(y_GABA_B_{0} - z_GABA_B_{0})) * w_GABA_B_{0}  :amp\n'
                    'dx_GABA_B_{0}/dt = -x_GABA_B_{0}/t_GABA_B_decay_{0} + s_GABA_B_{0}/t_GABA_B_rise_{0}  :1\n'
                    'dy_GABA_B_{0}/dt = -y_GABA_B_{0}/t_GABA_B_decay_slow_{0} + s_GABA_B_{0} * (1/t_GABA_B_rise_{0} + 1/t_GABA_B_decay_{0} - 1/t_GABA_B_decay_slow_{0})  :1\n'
                    'dz_GABA_B_{0}/dt = -z_GABA_B_{0} * (1/t_GABA_B_rise_{0} + 1/t_GABA_B_decay_slow_{0}) + s_GABA_B_{0} * (1/t_GABA_B_decay_{0} - 1/t_GABA_B_decay_slow_{0})  :1\n'
                    'ds_GABA_B_{0}/dt = -s_GABA_B_{0} * (1/t_GABA_B_rise_{0} + 1/t_GABA_B_decay_{0})  :1'),

    # NMDA equations with instant rise (only decay kinetics):
    'NMDA': ('I_NMDA_{0} = g_NMDA_{0} * (E_NMDA-V) * s_NMDA_{0} / (1 + Mg_con * exp(-Alpha_NMDA*(V/mV+Gamma_NMDA)) / Beta_NMDA) * w_NMDA_{0}  :amp\n'
             'ds_NMDA_{0}/dt = -s_NMDA_{0}/t_NMDA_decay_{0}  :1'),

    # NMDA equations with rise and decay kinetics:
    'NMDA_rd': ('I_NMDA_{0} = g_NMDA_{0} * (E_NMDA-V) * x_NMDA_{0} / (1 + Mg_con * exp(-Alpha_NMDA*(V/mV+Gamma_NMDA)) / Beta_NMDA) * w_NMDA_{0}  :amp\n'
                'dx_NMDA_{0}/dt = (-x_NMDA_{0}/t_NMDA_decay_{0}) + s_NMDA_{0}/ms  :1\n'
                'ds_NMDA_{0}/dt = -s_NMDA_{0} / t_NMDA_rise_{0}  :1'),

    # Ornstein-Uhlenbeck noise current (randn-based, see Compartment.noise):
    'noise': 'dI_noise/dt = (mean_noise-I_noise) / tau_noise + sigma_noise * (sqrt(2/(tau_noise*dt)) * randn()) :amp'
}


# GABA_A is the same model as GABA, with its own names (I_GABA_A_..., E_GABA_A).
for _lib in (library, library_point):
    for _key in ('GABA', 'GABA_rd'):
        _lib[_key.replace('GABA', 'GABA_A')] = _lib[_key].replace('GABA', 'GABA_A')
del _lib, _key
