#figure(
  table(
    columns: (1.7fr, 1.0fr, 1.0fr, 0.9fr, 0.9fr, 0.9fr, 0.9fr),
    align: (left, center, center, center, center, center, center),
    table.header([*Library*], [*SSIM 1x*], [*SSIM 4x*], [*Max Shift 1x (px)*], [*H/V Slant %*], [*SVGO Gzip ΔB*], [*Embed (ms)*]),
    [Bootstrap Icons (16x16)], [0.9993], [0.9975], [0.038], [75.0%], [+33.9 B], [29.0],
    [Heroicons (24x24)], [0.9989], [0.9980], [0.038], [72.4%], [+22.8 B], [15.4],
    [Material Symbols (960x960)], [0.9993], [0.9883], [0.065], [64.8%], [+20.4 B], [4.6],
    [Simple Icons Logos (24x24)], [0.9993], [0.9975], [0.037], [82.4%], [-103.6 B], [42.7],
  ),
  caption: [Per-Library Perceptual Fidelity (resvg SSIM), H/V Edge Slant Rate, Post-SVGO Gzip Delta, and Runtime.],
) <tab:fidelity-overhead>
