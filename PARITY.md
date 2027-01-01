# Parity with aiogram 3.34.0

One section per module: what maps to what, and every difference. Filled in by whoever ports the module.

## types, methods, enums, client.bot (generated)
- All 428 types, 194 methods, 38 unions, 38 enums and 189 shortcuts are generated from the live Python models.
- Checked against Python by `tools/diff_api.py` (random objects: decode + encode of types, form fields of methods).
- `extra="allow"`: unknown fields of an update stay available in `ctx.raw`, but typed objects don't keep them.
- Enum members are constants (`aiogram.enums.ParseMode.HTML`) because the models store plain values (`use_enum_values`).
- `attach://` names are `file0`, `file1`, ... instead of random tokens.

## testing: the data side (`aiogram/test/{world,blueprint,markup,rich,rejections,errors,flood,synthesis,calls,overrides,defaults}.py`)
Namespace `aiogram.testing` (`test` is a keyword), rejections in `aiogram.testing.rejections`. Files under `aiogram/src/testing/`:
`world`, `chats`, `members`, `rights`, `states`, `clock` (world.py), `blueprint`, `markup`, `rich`, `rejections`, `errors`, `flood`,
`synthesis`, `calls`, `overrides`; `schema` + generated `schema_data` replace walking the pydantic models (`tools/gen_testing.py`),
`text` + generated `unicode_data` are Python's `str.lower()`, `isdigit()` and letter classes (`tools/gen_testing_unicode.py`, run it with the venv's Python).

How it maps
- `World` is a plain owned value and can sit behind a `Mutex` (`shared_world_tests.blood` does it with a small fake session).
  Dicts of states are `Vec`s in insertion order. `world.chat(id)?` lends; `world.chat_at(id)?` gives the place to change `world.chats[c]`.
  The same pair exists for the other states; `chat.topics[0]` is always the General topic (`general_topic` in Python).
- `WorldLookupError`, `ApiRejection`, `SynthesisError`, `NoSuchCallError` are failures with Python's texts; `ValueError`/`TypeError` are `DeclarationError`.
- Blueprint `add_*` return ids (users, chats, connections, links, gifts) or places (topics, polls) instead of spec objects.
  `build()` reads the clock, `build_at(start)` doesn't. `UserSpec`, `CommunitySpec` and `BusinessConnectionSpec` are the state types.
- A method is the `aiogram.client.Request` a session receives. `decode_call<SendMessage>(request)` gives the typed method back.
- Synthesized results are JSON; `from_value<T>` types them. Types are spelled `Message`, `[Message]`, `@ChatMemberUnion`.
- `edit`-like functions take a closure: `chat.update_message(id) { m => m.text = .Some("new") }?`.

Differences
- Messages carry no bot, so `mounting.py`, `World.bind`, `bound_bot` and `ChatRegistry` have no counterpart; values can't be shared between
  two worlds. Python refreshes `bot.me()` when `bot_group_privacy` changes; whoever owns the `Bot` has to do it from `world.bot_me()`.
- `World` has no `==`; the states have, and it minds the order of their lists.
- A request doesn't say whether a field was `None` or left out, so `decode_call` gives `.Default` for an unsent field with a bot default.
  It leaves empty texts out: a missing field equals `""` in an override, and `editMessageText` with neither text nor rich message is refused as
  `message text is empty` (Python refuses only `""`). Uploads read back as `attach://fileN`, see `uploaded_file`.
- The clock has nanoseconds, dates of the Bot API whole seconds, rounded as aiogram writes them. In Python a date made while the clock stands
  between two seconds keeps the fraction.
- Overrides: conditions are data (`where_contains`, `where_one_of`) or a name (`when`) that the caller of `take` runs, because a stored
  function can't be shared between tasks. `returns` takes what the method returns; anything else fails to decode. No `with` block: cancel the
  handle. An error's kind carries its `retry_after`, so Python's refusal of half-built exceptions can't happen.
  The refusal of an unknown field says `.when(name)` where Python says `.where(lambda call: ...)`. Python's overrides have no delays, so neither do these.
- `rejection_of` reads the text back and sees through `perturb`; Python remembers the exception object instead.
- The synthesizer also builds dates and unions inside an `Optional` or a list, where Python raises `SynthesisError` (31 to 35 fields hit in a run
  of `diff_world.py synth`; no method's result is among them). `RichTextUnion` is refused as in Python.
- `newest_match` has no "the predicate raised" report: a predicate returns a `bool`. Waiting itself (`wait_for_message`) needs waiting.py;
  `chat.wait_timeout(..)` already builds its message.
- A number of more than 4300 digits in a `tg://user?id=` link is no number; Python crashes with `ValueError` there. The same for a bot token that
  starts with a digit like `²`.
- `resolve_defaults` has no counterpart: `Bot.build_request` resolves defaults before the session sees the call.
- `RATE_LIMITED_METHODS` is a list by hand, as modeling.py isn't ported; `diff_world.py tables` compares it with Python's.

Checked against Python with `tools/diff_world.py PART CASES SEED` (host: workspace member `diff_world`), 0 differences in the last run of each:
markup, commands (bot command entities), modes (parse modes over whole calls), synth, passed (files), rich, world (random declarations and up to
149 steps, all answers and the whole state), rules (overrides), floods, named (rejections read back), tables.

Python tests that wait for modeling, actors, environment, mounting, waiting, session or plugin (everything else in these files is ported, on the
functions of this part where Python goes through an environment, often several tests in one; tests of identity, binding, `ChatRegistry`,
tuples, sets and made-up pydantic classes don't apply):
- `test_errors.py`
  - `TestErrorPipeline`: `test_error_handler_receives_the_exception`, `test_handlers_can_catch_the_error_themselves`, `test_state_is_unchanged_after_a_failed_call`
  - `TestThePublicSurface`: `test_every_toolkit_error_is_re_exported`, `test_the_drain_error_is_re_exported_too`, `test_the_background_task_error_is_the_drain_errors_base`
- `test_rejections.py`
  - `TestTheRegistry`: `test_only_this_package_builds_a_rejection_from_a_literal`, `test_the_documentation_dates_the_sources`
  - `TestPerturbingTheDescriptions`: `test_the_type_stays_and_the_text_goes`, `test_a_flood_keeps_its_wait`, `test_a_message_the_test_declares_is_left_alone`, `test_a_fallback_for_an_unknown_text_can_be_tested`, `test_the_default_keeps_the_texts`
- `test_rate_limits.py`
  - `TestOffByDefault`: `test_a_burst_goes_through`
  - `TestPerChat`: `test_a_second_message_in_the_same_second_is_refused`, `test_waiting_out_the_retry_lets_it_through`, `test_chats_are_limited_apart`, `test_every_message_producing_call_counts`, `test_an_album_counts_every_message_in_it`, `test_a_batch_counts_every_message_in_it`, `test_an_album_may_take_a_chat_over_its_limit`, `test_a_refused_send_is_not_counted`, `test_an_override_answers_before_the_limits`, `test_the_event_loop_clock_moves_the_window`
  - `TestPerGroup`: `test_twenty_a_minute_are_shared_across_topics`, `test_the_retry_after_is_the_truth`, `test_a_private_chat_is_not_a_group`
  - `TestRecipe`: `test_a_declared_flood_refusal`
  - `TestLocalChecksComeFirst`: `test_an_unknown_thread_answers_400`, `test_a_missing_reply_in_an_album_answers_400`, `test_a_missing_reply_answers_400`, `test_missing_rights_answer_400`, `test_a_valid_send_is_still_flooded`, `test_a_flooded_copy_of_a_poll_registers_no_poll`
  - `TestARefusedSendTakesNothing`: `test_no_id_is_used_up`
- `test_markup.py`
  - `TestRoundTrip`: `test_through_html`, `test_through_markdown_v2`, `test_pre_with_a_language_through_markdown_v2`, `test_a_mention_through_both`
  - `TestThroughTheBot`: `test_the_bots_default_parse_mode_applies`, `test_a_caption_and_its_edit`, `test_an_edited_text`, `test_a_media_groups_items`, `test_a_poll_question_and_options`, `test_the_bot_can_mention_itself`, `test_an_override_answers_before_parsing`, `test_a_date_survives_the_world`
  - `TestEmptyTexts`: `test_an_edit_to_nothing_is_refused`, `test_a_caption_that_parses_to_nothing_is_cleared`
  - `TestTheOrderOfTheRefusals`: `test_a_kicked_bot_hears_about_the_chat_before_a_blank_text`, `test_an_empty_text_is_refused_before_the_chat`, `test_the_thread_comes_before_a_blank_text`, `test_a_blank_ephemeral_edit_is_refused`
- `test_bot_command_entities.py`
  - `TestWhatAnActorSends`: `test_a_command_carries_its_entity`, `test_a_router_keying_on_entities_matches`, `test_a_text_without_one_has_none`, `test_explicit_entities_are_never_overridden`, `test_a_caption_gets_them_too`, `test_a_text_given_in_the_fields_is_read`, `test_a_group_a_channel_and_a_business_chat_too`, `test_a_reply_and_an_ephemeral_command_get_them`, `test_the_bots_own_messages_are_untouched`
- `test_rich_messages.py`
  - `TestRichContentIsCarried`: `test_a_copy_keeps_the_rich_content`
  - `TestEditingReplacesContent`: `test_text_becomes_rich`, `test_rich_becomes_text`, `test_media_replaces_rich_content`, `test_a_text_edit_without_markup_removes_the_keyboard`, `test_a_markup_edit_keeps_the_rich_content`
  - `TestRichButtonsAreClickable`: `test_a_button_block`, `test_a_button_nested_in_text`, `test_a_rich_button_object`, `test_the_keyboard_comes_before_the_blocks`, `test_a_rich_button_in_another_chat_is_named`, `test_a_deep_link_from_a_rich_button`, `test_a_rich_button_object_without_a_url_cannot_be_followed`
- `test_overrides.py`
  - `TestOverrides`: `test_returns_wins_over_modeling`, `test_returns_wins_over_synthesis`, `test_overrides_do_not_leak_between_environments`
  - `TestBlockedSugar`: `test_a_block_accepts_a_declaration_rather_than_an_id`
  - `TestBlockedCoversMoreThanDelivery`: `test_another_chat_is_untouched_by_any_of_it`
  - `TestNeverMatchedOverridesAreNamed`: `test_a_wait_timeout_names_them_too`, `test_a_broadcast_timeout_names_them_as_well`
  - `TestASimulationIsNotAnExpectation`: `test_a_timeout_inside_a_block_has_a_clean_footer`, `test_assert_overrides_consumed_passes_inside_a_block_that_fired`
- `test_default_chat_permissions.py`
  - `TestWhatAChatReports`: `test_setting_the_permissions_replaces_them`
  - `TestTheSameValueIsEnforced`: `test_a_plain_member_bot_sends_what_the_defaults_allow`, `test_what_the_chat_stopped_allowing_is_refused`, `test_the_chat_defaults_bound_a_restricted_bot_too`, `test_restricting_with_the_defaults_restricts_nothing`
- `test_defaults.py`
  - `test_environments_sharing_a_blueprint_do_not_share_its_defaults`
- `TestRoundTrip` only needs `aiogram.utils.text_decorations`, which is on another branch.
- All other files of `tests/test_testing/` belong to the modules still to be ported. Their few tests of this part are in `more_tests.blood`.
