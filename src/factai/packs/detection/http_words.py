"""Words of HTTP that the rules name, written letter by letter.

Which letters a search without regard to case takes for `s` and `i` changes from one
engine to another.
"""

BASIC = r"[Bb][Aa][Ss\u017f][Ii\u0130\u0131][Cc]"
BEARER = r"[Bb][Ee][Aa][Rr][Ee][Rr]"
AUTHORIZATION = (
    r"[Aa][Uu][Tt][Hh][Oo][Rr][Ii\u0130\u0131][Zz][Aa][Tt][Ii\u0130\u0131][Oo][Nn]"
)
