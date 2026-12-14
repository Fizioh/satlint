# Data licences and attribution

satlint does not redistribute any of the datasets below. It queries or downloads them from
their publishers at run time, into local caches that are ignored by git. Downloaded data
(FITS images, orbital elements, catalogues) is never committed to this repository; tests use
small fixtures in `tests/fixtures/` instead. Each dataset keeps its own licence.

This file records, for each source, what satlint uses it for, its licence or terms, the
attribution to show and what it says about redistribution, with a link to the official page.
Terms were checked against the publishers' official pages on 2026-12-14. Publishers can
change their terms at any time: the official page always wins over this summary. Points we
could not confirm on an official page are marked **To be verified**.

## Summary

| Source | satlint uses it for | Licence or terms | Redistribution |
| --- | --- | --- | --- |
| [IAU CPS SatChecker](#iau-cps-satchecker) | Historical orbital elements and predicted positions | No licence stated | To be verified |
| [CelesTrak](#celestrak-gp-and-supplemental-gp) | Current GP elements; supplemental GP for Starlink | No licence stated; usage policy | To be verified |
| [Space-Track.org](#space-trackorg) | Fallback source of orbital elements | User agreement | Basic SSA data (TLE, OMM, SATCAT, decay) allowed with citation; derived products to be verified; other data needs approval |
| [MAST (HST)](#mast-hst) | HST ACS images for comparison with acstools | Public domain (CC0) once out of exclusive access | Allowed |
| [IRSA (ZTF)](#irsa-ztf) | Main reference images | No licence stated | To be verified |
| [NOIRLab Astro Data Archive (DECam)](#noirlab-astro-data-archive-decam) | DECam reference images | No licence stated | To be verified |
| [Trailblazer](#trailblazer) | Satellite-streaked FITS images | No licence stated for images | To be verified |

## IAU CPS SatChecker

- **Use in satlint:** source of orbital element history and predicted satellite positions
  for the time of an exposure. satlint calls the service; it does not re-implement it.
- **Licence or terms:** **To be verified.** The documentation states no licence, terms of
  use or rate limit. The only rights statement is "© Copyright 2026, IAU Centre for the
  Protection of Dark and Quiet Sky from Satellite Constellation Interference". Results are
  limited to 1000 points per request.
- **Upstream data:** SatChecker draws its elements from Space-Track and CelesTrak, including
  CelesTrak supplemental elements from operators. Whether the Space-Track terms below follow
  the elements served by SatChecker is **To be verified**.
- **Attribution** (requested on the acknowledgements page):

  > This research made use of data and/or services provided by the International
  > Astronomical Union Centre for the Protection of the Dark and Quiet Sky (IAU CPS) SatHub.

  The same page also credits NSF support (grants AST 2332735 and AST 2332736) and NSF
  NOIRLab hosting.
- **Redistribution:** **To be verified.** Nothing is stated.
- **Official pages:** <https://satchecker.readthedocs.io/en/latest/acknowledgements.html>,
  <https://satchecker.readthedocs.io/en/latest/notes.html>

## CelesTrak (GP and supplemental GP)

- **Use in satlint:** current general perturbations (GP) elements; supplemental GP (SupGP)
  elements for Starlink, which CelesTrak derives from the ephemerides SpaceX publishes in
  its public data repository.
- **Licence or terms:** **To be verified.** Neither the usage policy nor the supplemental GP
  page names a licence. CelesTrak describes its data as freely available to all users. The
  supplemental GP page credits each operator and says some data is used "with permission
  from" the operator.
- **Usage limits** (usage policy):
  - GP data updates once every 2 hours; supplemental GP: use a 2-hour minimum as well.
  - Download only the data you need, when you are going to use it, and only once per update.
  - Do not query the directory listings more than once per hour.
  - After HTTP 500 or 503 responses, stop all requests for at least 15 minutes.
  - satlint must cache elements and respect these rules.
- **Attribution:** none required on the official pages. satlint credits "Orbital elements:
  CelesTrak (https://celestrak.org)", and names the operator for supplemental GP elements.
- **Redistribution:** **To be verified.** Nothing is stated. The GP elements come from US
  Space Surveillance Network data, also distributed by Space-Track under the terms below.
- **Official pages:** <https://celestrak.org/usage-policy.php>,
  <https://celestrak.org/NORAD/elements/supplemental/>

## Space-Track.org

- **Use in satlint:** fallback source of orbital elements (TLE or OMM) when SatChecker and
  CelesTrak cannot answer. Credentials are read only from environment variables and are
  never stored in the repository.
- **Terms:** the Space-Track user agreement. Each user must use their own account and must
  not share credentials. The government may change the terms or end the agreement at any
  time.
- **What the user agreement says on redistribution:** "The User agrees not to transfer any
  data or technical information received from this website" to any other entity without
  prior express approval.
- **Blanket approval for basic data** (section "SSA Sharing & Orbital Data Requests",
  "Redistribution of Basic SSA Information"): "USSPACECOM has provided express blanket
  approval for transfer/redistribution of basic SSA data and services accessed via
  www.Space-Track.org conditioned on appropriate citation." Basic SSA data are defined as
  Two-Line Elements (TLEs) and Orbital Mean-element Messages (OMMs), SATCAT, and Satellite
  Decay and Reentry Data. "Publications of analysis based on USSPACECOM data also require
  appropriate citations."
- **Other data:** advanced services are available only to entities that sign an SSA Sharing
  Agreement with USSPACECOM, and permission to redistribute other data goes through an
  Orbital Data Request. satlint uses only basic data (TLE and OMM).
- **Consequence for a public catalogue:**
  - TLE and OMM elements fall under the blanket approval: a public catalogue may include
    them, with a citation.
  - Predicted positions and matches computed from them are analysis based on USSPACECOM
    data, which requires a citation. The documentation does not say explicitly whether such
    derived products are covered by the blanket approval or by the user agreement's
    no-transfer clause: **To be verified** (by an Orbital Data Request if needed) before a
    public catalogue built from Space-Track elements is published.
  - Space-Track does not define "appropriate citation": the exact wording is
    **To be verified**. Until then satlint credits "Orbital elements: USSPACECOM, via
    Space-Track.org".
- **Usage limits** (API use guidelines): fewer than 30 queries per minute and 300 per hour;
  automated scripts must also respect the retrieval rate of each data type. Accounts can be
  suspended for violations.
- **Official pages:** <https://www.space-track.org/documentation#/user_agree>,
  <https://www.space-track.org/documentation#/odr>,
  <https://www.space-track.org/documentation#/api>

## MAST (HST)

- **Use in satlint:** HST ACS images, to compare satlint with the acstools detector
  (`findsat_mrt`) on the same data.
- **Licence:** MAST states that most of its data are in the public domain and, under NASA
  policy, CC0, with no restrictions on use. Data from active missions can be in an exclusive
  access period for a few months to about a year after observation; satlint uses only public
  data.
- **Attribution:** publications are expected to acknowledge the mission and usually STScI.
  The HST text begins "This research is based on observations made with the NASA/ESA Hubble
  Space Telescope" and credits STScI, operated by AURA under NASA contract NAS5-26555, with
  the program identifiers. Use the exact text from the mission acknowledgements page.
- **Redistribution:** allowed for public-domain (CC0) data.
- **Official pages:** <https://archive.stsci.edu/publishing/data-use>,
  <https://archive.stsci.edu/publishing/mission-acknowledgements>

## IRSA (ZTF)

- **Use in satlint:** Zwicky Transient Facility (ZTF) images from the public data releases,
  the main reference dataset. The latest release listed by IRSA is Data Release 24
  (2026-01-22).
- **Licence or terms:** **To be verified.** Neither IRSA nor the ZTF release pages state a
  licence. ZTF data enter public releases after an 18-month proprietary period. IRSA does
  not routinely allow bulk download of whole mission datasets.
- **Attribution:**
  - IRSA: the text on the IRSA acknowledgement page, which begins "This research has made
    use of the NASA/IPAC Infrared Science Archive".
  - ZTF: the acknowledgement given in the release notes, which differs for data taken
    before 1 December 2020 (Phase I) and on or after that date (Phase II), and the canonical
    papers Masci et al. (2019) and Bellm et al. (2019).
- **Redistribution:** **To be verified.** Nothing is stated; IRSA directs data-use questions
  to irsasupport@ipac.caltech.edu.
- **Official pages:** <https://irsa.ipac.caltech.edu/ack.html>,
  <https://irsa.ipac.caltech.edu/Missions/ztf.html>,
  <https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/ztf_release_notes_latest>,
  <https://irsa.ipac.caltech.edu/docs/knowledgebase/general.html>

## NOIRLab Astro Data Archive (DECam)

- **Use in satlint:** Dark Energy Camera (DECam) images, public data only.
- **Licence or terms:** **To be verified.** The archive pages state no licence. The
  proprietary period is usually 18 months, after which data is publicly accessible; no
  account is needed for public data.
- **Attribution** (NOIRLab scientific acknowledgments):
  - "This research draws upon DECam data as distributed by the Astro Data Archive at NSF
    NOIRLab."
  - plus the DECam credit, which begins "This project used data obtained with the Dark
    Energy Camera (DECam)" and continues with the Dark Energy Survey funding text. Use the
    exact text from the official page.
- **Redistribution:** **To be verified.** Nothing is stated.
- **Official pages:** <https://noirlab.edu/science/about/scientific-acknowledgments>,
  <https://astroarchive.noirlab.edu/faq/>,
  <https://noirlab.edu/science/library/publications/dark-energy-camera/acknowledgments-in-papers>

## Trailblazer

- **Use in satlint:** FITS images affected by satellite streaks, from the open repository
  run by the DiRAC Institute (University of Washington) as part of the IAU CPS SatHub.
- **Licence or terms:** **To be verified.** The site and the repository README state no
  licence for the images. The repository code is listed as MIT on GitHub. Each image may
  also carry the terms of the archive or observatory it came from (**To be verified** per
  image).
- **Attribution:** the README asks: "If you make use of Trailblazer in your research, please
  cite this repository, e.g., in a footnote."
- **Redistribution:** **To be verified.** Nothing is stated.
- **Official pages:** <https://trailblazer.dirac.dev>,
  <https://github.com/dirac-institute/trailblazer>, <https://cps.iau.org/sathub>
