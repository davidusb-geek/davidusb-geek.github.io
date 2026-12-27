---
layout: page
title: EMHASS — Energy Management for Home Assistant
description: Linear-programming energy management optimization framework in Python with native Home Assistant integration.
img: assets/img/emhass_logo.png
importance: 1
category: Smart Home & Energy
permalink: /projects/emhass/
github: https://github.com/davidusb-geek/emhass
---

<div class="row justify-content-sm-center mb-4">
  <div class="col-sm-8">
    {% include figure.liquid loading="eager" path="assets/img/emhass_logo.png" class="img-fluid rounded z-depth-1" alt="EMHASS logo" %}
  </div>
</div>

I created **EMHASS** (*Energy Management for Home Assistant*), written in Python, to implement an optimized energy management strategy for a household with easy integration into Home Assistant. The main contribution of this project is that the energy management strategy is mathematically **optimized** using **Linear Programming (LP)**.

The typical use case is a household equipped with solar PV panels and already using Home Assistant to control (`on`/`off` or modulated) deferrable loads—such as a water heater, pool pump, EV charger, or dispatchable appliances—optionally paired with a home battery (such as a Powerwall) to maximize PV self-consumption. Home Assistant provides sensors measuring PV generation, total household load, and controllable load consumption, alongside its [Home Energy Management Dashboard](https://www.home-assistant.io/blog/2021/08/04/home-energy-management/).

### Why Mathematical Optimization?

How can we be certain that our devices are managed optimally? Is a fixed schedule for deferrable loads the best choice? When should we force a battery charge or discharge, or start the water heater? This is a classic **Energy Management System (EMS)** problem:

- **Rule-based / heuristic control** (fixed timers, simple power thresholds) is easy to implement and robust, but **optimality is never guaranteed**.
- **EMHASS** provides a clean, configuration-driven framework so anyone running Home Assistant can compute and apply the mathematically optimal schedule for household energy flows using forecasts of PV generation, household consumption, and electricity tariffs.

### Real-World Household Results

When designing and testing EMHASS in my own home, I estimated a **5% to 8% daily gain** compared to a rule-based approach. My installation consists of a **5 kWp PV plant** on a **9 kVA** grid connection with two import tariff periods (peak and off-peak hours) and a feed-in tariff for surplus PV energy exported to the grid (without a battery stack, where the added flexibility would yield an even larger gain).

In practice, EMHASS automatically decides when to run the water heater and pool pump:

- On a **clear-sky day**, the optimizer schedules deferrable loads during peak solar production hours.
- On a **heavily overcast day**, the optimizer automatically shifts those loads to night-time off-peak tariff hours (e.g., 9 PM to 2 AM), driven by day-ahead forecasts of both solar production and household load.

Other academic and open-source tools offer LP/MILP energy management—such as the excellent [OMEGAlpes](https://gricad-gitlab.univ-grenoble-alpes.fr/omegalpes/omegalpes) package developed at G2ELab in Grenoble—while EMHASS specifically prioritizes **simplicity via configuration files** and **turnkey integration with Home Assistant** as a natural complement to the Home Assistant Energy Dashboard.

### Links & Documentation

- **GitHub Repository:** [github.com/davidusb-geek/emhass](https://github.com/davidusb-geek/emhass)
- **Home Assistant Add-on:** [github.com/davidusb-geek/emhass-add-on](https://github.com/davidusb-geek/emhass-add-on)
- **Documentation:** [emhass.readthedocs.io](https://emhass.readthedocs.io/)
