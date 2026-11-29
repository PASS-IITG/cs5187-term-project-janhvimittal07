* 2026-11-21 04:57:10 start: 8.0 h, model opus, cases 300, rounds/target 3, min free 1.5 GB, 6.2 GB available
* 2026-11-21 04:57:10 target clauses (planner, switch , score 80)
* 2026-11-21 05:01:50 hunt_pg3_clauses_r1: rejected by the static check: ['syntax error: invalid syntax (<unknown>, line 1)']
* 2026-11-21 05:21:59 hunt_pg3_clauses_r2: quality=ok valid=95% reach=None trees=352 hits=13 {'norec_diff': 13}
* 2026-11-21 05:22:08 hunt_pg3_clauses_r2: triage {'candidate_new': 8, 'duplicate': 2}
* 2026-11-21 05:22:08 clauses: 8 candidate(s) -> CANDIDATES.md
* 2026-11-21 05:32:17 hunt_pg3_clauses_r3: quality=ok valid=100% reach=None trees=705 hits=11 {'norec_diff': 11}
* 2026-11-21 05:32:24 hunt_pg3_clauses_r3: triage {'candidate_new': 10}
* 2026-11-21 05:32:24 clauses: 10 candidate(s) -> CANDIDATES.md
* 2026-11-21 05:42:50 hunt_pg3_clauses_r3 scale run: 1500 cases, hits=57 {'norec_diff': 57}
* 2026-11-21 05:42:56 hunt_pg3_clauses_r3_scale: triage {'candidate_new': 10}
* 2026-11-21 05:42:56 target plancat (planner, switch , score 72)
* 2026-11-21 05:49:57 hunt_pg3_plancat_r1: quality=ok valid=100% reach=None trees=21 hits=116 {'self_check': 86, 'tlp_diff': 23, 'norec_diff': 7}
* 2026-11-21 05:50:03 hunt_pg3_plancat_r1: triage {'candidate_new': 6, 'duplicate': 4}
* 2026-11-21 05:50:03 plancat: 6 candidate(s) -> CANDIDATES.md
* 2026-11-21 05:58:15 hunt_pg3_plancat_r2: LLM call failed: claude exited 1: stderr='' stdout='API Error: Unable to connect to API: SSL certificate hostname mismatch'
* 2026-11-21 05:58:15 LLM failure 1/4: waiting 300 s before retrying
* 2026-11-21 06:03:19 hunt_pg3_plancat_r2: LLM call failed: claude exited 1: stderr='' stdout='API Error: Unable to connect to API: SSL certificate hostname mismatch'
* 2026-11-21 06:03:19 switching the generator author from opus to the fallback sonnet (primary model failed 2 times in a row)
* 2026-11-21 06:03:19 LLM failure 2/4: waiting 600 s before retrying
* 2026-11-21 06:14:27 hunt_pg3_plancat_r2: quality=ok valid=94% reach=None trees=25 hits=0 {}
* 2026-11-21 06:15:20 hunt_pg3_plancat_r3: quality=LOW DIVERSITY - NOT A REAL TEST valid=0% reach=None trees=0 hits=0 {}
* 2026-11-21 06:19:12 hunt_pg3_plancat_r2 scale run: 1500 cases, hits=0 {}
* 2026-11-21 06:19:12 target subselect (planner, switch , score 70)
* 2026-11-21 06:23:51 hunt_pg3_subselect_r1: quality=ok valid=95% reach=None trees=154 hits=0 {}
* 2026-11-21 06:25:49 hunt_pg3_subselect_r2: quality=ok valid=100% reach=None trees=697 hits=0 {}
* 2026-11-21 06:41:58 hunt_pg3_subselect_r3: quality=ok valid=91% reach=None trees=895 hits=0 {}
* 2026-11-21 07:22:05 hunt_pg3_subselect_r3 scale run: 1498 cases, hits=2 {'error_diff': 1, 'timeout': 1}
* 2026-11-21 07:23:06 hunt_pg3_subselect_r3_scale: triage {'low_priority': 1}
* 2026-11-21 07:23:06 target relnode (planner, switch , score 53)
* 2026-11-21 07:24:37 hunt_pg3_relnode_r1: quality=ok valid=100% reach=None trees=395 hits=0 {}
* 2026-11-21 07:26:08 hunt_pg3_relnode_r2: quality=ok valid=96% reach=None trees=134 hits=0 {}
* 2026-11-21 07:28:06 hunt_pg3_relnode_r3: quality=ok valid=91% reach=None trees=171 hits=0 {}
* 2026-11-21 07:36:34 hunt_pg3_relnode_r3 scale run: 1500 cases, hits=1 {'error_diff': 1}
* 2026-11-21 07:36:37 hunt_pg3_relnode_r3_scale: triage {'low_priority': 1}
* 2026-11-21 07:36:37 target prepjointree (planner, switch , score 52)
* 2026-11-21 07:39:30 hunt_pg3_prepjointree_r1: quality=ok valid=100% reach=None trees=198 hits=0 {}
* 2026-11-21 07:42:46 hunt_pg3_prepjointree_r2: quality=ok valid=100% reach=None trees=74 hits=0 {}
* 2026-11-21 09:21:17 start: 8.0 h, model opus, cases 300, rounds/target 3, min free 1.5 GB, 6.5 GB available
* 2026-11-21 09:21:17 target prepjointree (planner, switch , score 52)
* 2026-11-21 09:36:46 hunt_pg3_prepjointree_r3: quality=ok valid=100% reach=None trees=1369 hits=0 {}
* 2026-11-21 10:00:46 hunt_pg3_prepjointree_r3 scale run: 1499 cases, hits=1 {'timeout': 1}
* 2026-11-21 10:00:46 hunt_pg3_prepjointree_r3_scale: triage {}
* 2026-11-21 10:00:46 target equivclass (planner, switch , score 39)
* 2026-11-21 10:08:22 hunt_pg3_equivclass_r1: quality=ok valid=100% reach=None trees=1186 hits=0 {}
* 2026-11-21 10:19:46 hunt_pg3_equivclass_r2: quality=ok valid=100% reach=None trees=1367 hits=1 {'error_diff': 1}
* 2026-11-21 10:20:47 hunt_pg3_equivclass_r2: triage {'low_priority': 1}
* 2026-11-21 10:27:43 hunt_pg3_equivclass_r3: quality=ok valid=100% reach=None trees=1381 hits=0 {}
* 2026-11-21 10:40:19 hunt_pg3_equivclass_r3 scale run: 1500 cases, hits=0 {}
* 2026-11-21 10:40:19 target prepunion (planner, switch , score 36)
* 2026-11-21 10:43:35 hunt_pg3_prepunion_r1: LLM call failed: claude exited 1: stderr='' stdout='API Error: Unable to connect to API: SSL certificate hostname mismatch'
* 2026-11-21 10:43:35 LLM failure 1/4: waiting 300 s before retrying
* 2026-11-21 10:58:28 hunt_pg3_prepunion_r1: quality=ok valid=96% reach=None trees=1116 hits=2 {'self_check': 2}
* 2026-11-21 10:58:30 hunt_pg3_prepunion_r1: triage {'candidate_new': 2}
* 2026-11-21 10:58:30 prepunion: 2 candidate(s) -> CANDIDATES.md
* 2026-11-21 11:10:01 hunt_pg3_prepunion_r2: quality=ok valid=100% reach=None trees=1447 hits=0 {}
* 2026-11-21 12:21:08 start: 8.0 h, model opus, cases 300, rounds/target 3, min free 1.5 GB, 6.5 GB available
* 2026-11-21 12:21:08 target prepunion (planner, switch , score 36)
* 2026-11-21 12:24:06 start: 8.0 h, model opus, cases 300, rounds/target 3, min free 1.5 GB, 6.5 GB available
* 2026-11-21 12:24:06 target prepunion (planner, switch , score 36)
* 2026-11-21 12:24:36 start: 8.0 h, model opus, cases 300, rounds/target 3, min free 1.5 GB, 6.5 GB available
* 2026-11-21 12:24:36 target prepunion (planner, switch , score 36)
* 2026-11-21 12:33:46 hunt_pg3_prepunion_r3: quality=ok valid=91% reach=None trees=1236 hits=0 {}
* 2026-11-21 12:47:41 hunt_pg3_prepunion_r3 scale run: 1500 cases, hits=3 {'config_diff': 2, 'tlp_diff': 1}
* 2026-11-21 12:47:44 hunt_pg3_prepunion_r3_scale: triage {'candidate_new': 3}
* 2026-11-21 12:47:44 target predtest (planner, switch , score 24)
* 2026-11-21 12:50:54 hunt_pg3_predtest_r1: LLM call failed: claude exited 1: stderr='' stdout="You've hit your 5-hour limit · resets 8pm (Asia/Kolkata)"
* 2026-11-21 12:50:54 LLM failure 1/4: waiting 300 s before retrying
* 2026-11-21 12:55:57 hunt_pg3_predtest_r1: LLM call failed: claude exited 1: stderr='' stdout="You've hit your 5-hour limit · resets 8pm (Asia/Kolkata)"
* 2026-11-21 12:55:57 switching the generator author from opus to the fallback sonnet (primary model failed 2 times in a row)
* 2026-11-21 12:55:57 LLM failure 2/4: waiting 600 s before retrying
* 2026-11-21 13:06:01 hunt_pg3_predtest_r1: LLM call failed: claude exited 1: stderr='' stdout="You've hit your 5-hour limit · resets 8pm (Asia/Kolkata)"
* 2026-11-21 13:06:01 predtest: deferred (its LLM calls keep failing); moving to the next target
* 2026-11-21 13:06:01 target predtest (planner, switch , score 24)
* 2026-11-21 13:06:04 hunt_pg3_predtest_r1: LLM call failed: claude exited 1: stderr='' stdout="You've hit your 5-hour limit · resets 8pm (Asia/Kolkata)"
* 2026-11-21 13:06:04 LLM unavailable 4 times in a row (usage limit?): stopping. Nothing is lost; resume later with the same --run pg3
* 2026-11-21 13:06:04 stop: 25 LLM calls, 39 candidates, 0.69 h awake
