raw = "Find the output of the following program:#d = {'GFG' : 1, #'Facebook' : 2, #'Google' : 3}#for (key, values) in d.items():#~~~print(key, values, end = \" \")"

text = raw.replace('#', '\n').replace('~', '\t')
print(text)
