{#
  One ID per account: bank ID + account number.
  - The transactions file writes bank IDs with extra leading zeros ("0021174"), the accounts file does not.
  - The account number alone is not unique: 8 numbers exist at two different banks.
#}
{% macro account_id(bank_id, account_number) -%}
    ltrim({{ bank_id }}, '0') || '-' || {{ account_number }}
{%- endmacro %}
