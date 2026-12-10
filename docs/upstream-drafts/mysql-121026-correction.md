# Correction comment for MySQL #121026 (user posts; CAPTCHA)

Correction to my earlier comment: the NOT EXISTS + IN example is not wrong under the default optimizer_switch. My
server had non-default global settings left over from another test tool. On a freshly started 26.10.0.1 server it
returns the single row 5. It returns 5, 5 only with

    SET SESSION optimizer_switch = 'block_nested_loop=off,materialization=off,firstmatch=off';

so it may not be the same issue as this report. Sorry for the noise.
